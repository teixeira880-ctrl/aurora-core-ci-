"""Loopback HTTP interface for the Aurora laboratory."""
import argparse
import hmac
import json
import os
import re
import socket
import time
from fractions import Fraction
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import sqlite3

from rc576_memory import SkillStore
from rc59_research import load_corpus
from rc577_science import MAX_SAMPLES, evaluate, evaluate_bounded, rational

MAX_BODY = 8192
SCIENCE_FIELDS = {"operation", "nodes", "values", "point", "order", "bounds",
                  "curvature", "tolerance", "sample_error"}


def parse_rational(value):
    if isinstance(value, str) and re.fullmatch(r"-?\d{1,39}(?:/\d{1,39})?", value, re.ASCII):
        value = Fraction(value)
    return rational(value)


def parse_list(data, limit=MAX_SAMPLES):
    if type(data) is not list or len(data) > limit:
        raise ValueError("invalid rational array")
    return [parse_rational(value) for value in data]


def object_pairs(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON field")
    return result


def science_request(data, bounded):
    options = dict(data)
    if set(options) - SCIENCE_FIELDS:
        raise ValueError("unknown field")
    operation = options.pop("operation")
    nodes = parse_list(options.pop("nodes"))
    values = parse_list(options.pop("values"))
    if "bounds" in options:
        options["bounds"] = parse_list(options["bounds"], 2)
    for name in ("point", "curvature", "tolerance", "sample_error"):
        if name in options:
            options[name] = parse_rational(options[name])
    return (evaluate_bounded if bounded else evaluate)(operation, nodes, values, **options)


class LoopbackServer(HTTPServer):
    def __init__(self, port, handler):
        super().__init__(("127.0.0.1", port), handler)

    def get_request(self):
        client, address = super().get_request()
        client.settimeout(4)
        return client, address


class LabServer(LoopbackServer):
    def __init__(self, port, tokens, store, corpus=None, *, handler=None):
        # The API intentionally has no interface selection.
        scopes = {"science", "memory"}
        if corpus is not None:
            scopes.add("research")
        if (set(tokens) != scopes
                or any(not re.fullmatch(r"[!-~]{24,256}", value) for value in tokens.values())
                or len(set(tokens.values())) != len(scopes)):
            raise ValueError("provide distinct printable scope tokens of 24–256 characters")
        self.tokens = {scope: f"Bearer {token}".encode("ascii") for scope, token in tokens.items()}
        self.store = store
        self.corpus = corpus
        super().__init__(port, handler or LabHandler)

class LabHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def close_rejected_post(self):
        if self.command != "POST" or getattr(self, "_body_consumed", False):
            return
        # Deliver the response before closing a socket with unread bytes.
        deadline = time.monotonic() + 0.25
        remaining = MAX_BODY * 2
        try:
            self.connection.shutdown(socket.SHUT_WR)
            while remaining:
                budget = deadline - time.monotonic()
                if budget <= 0:
                    break
                self.connection.settimeout(budget)
                data = self.rfile.read1(remaining)
                if not data:
                    break
                remaining -= len(data)
        except OSError:
            pass

    def send_json(self, status, data):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)
        self.close_rejected_post()

    def check_origin(self):
        local = f"127.0.0.1:{self.server.server_port}"
        if self.headers.get("Host") not in {local, f"localhost:{self.server.server_port}"}:
            self.send_json(400, {"error": "invalid host"})
            return False
        return True

    def memory_store(self):
        return self.server.store

    def lending_store(self):
        return self.server.lending_store

    def authorized(self, scope):
        headers = self.headers.get_all("Authorization", [])
        provided = headers[0].encode("latin-1") if len(headers) == 1 else b""
        if hmac.compare_digest(provided, self.server.tokens[scope]):
            return True
        self.send_json(401, {"error": "unauthorized"})
        return False

    def read_json(self):
        if self.headers.get("Transfer-Encoding") is not None:
            raise ValueError("unsupported transfer encoding")
        lengths = self.headers.get_all("Content-Length", [])
        if len(lengths) != 1 or not re.fullmatch(r"[0-9]{1,5}", lengths[0]):
            raise ValueError("invalid content length")
        length = int(lengths[0])
        if length > MAX_BODY:
            raise OverflowError
        if self.headers.get_content_type() != "application/json":
            raise ValueError("expected JSON request")
        self._body_consumed = True
        raw = self.rfile.read(length)
        if len(raw) != length:
            raise ValueError("incomplete body")
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=object_pairs)
        if type(data) is not dict:
            raise ValueError("expected object")
        return data

    def do_GET(self):
        if not self.check_origin():
            return
        path = self.path.partition("?")[0]
        if path == "/v1/health":
            self.send_json(200, {"status": "ok", "api_version": "v1"})
            return
        match = re.fullmatch(r"/v1/skills/([a-f0-9]{64})", path)
        if not match:
            self.send_json(404, {"error": "not found"})
            return
        if not self.authorized("memory"):
            return
        try:
            record = self.memory_store().retrieve(match[1])
        except (sqlite3.Error, ValueError):
            self.send_json(503, {"error": "skill store unavailable"})
            return
        if record is None:
            self.send_json(404, {"error": "not found"})
        else:
            self.send_json(200, record.as_dict())

    def do_POST(self):
        if not self.check_origin():
            return
        path = self.path.partition("?")[0]
        if path == "/v1/research/search" and self.server.corpus is not None:
            if self.authorized("research"):
                self.process_json(self.search_corpus)
            return
        if path not in ("/v1/science/interpolant", "/v1/science/bounded"):
            self.send_json(404, {"error": "not found"})
            return
        if not self.authorized("science"):
            return
        self.process_json(lambda data: science_request(data, bounded=path.endswith("/bounded")))

    def search_corpus(self, data):
        if not {"query"} <= set(data) <= {"query", "limit"}:
            raise ValueError("invalid research request fields")
        return self.server.corpus.search(data["query"], limit=data.get("limit", 3))

    def process_json(self, operation):
        try:
            result = operation(self.read_json())
        except OverflowError:
            self.send_json(413, {"error": "body exceeds limit"})
        except (KeyError, TypeError, ValueError, ZeroDivisionError, RecursionError, TimeoutError):
            self.send_json(400, {"error": "invalid request"})
        else:
            self.send_json(200, result)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("database", type=Path)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--research-source", action="append", type=Path)
    args = parser.parse_args()
    tokens = {scope: os.environ.get(f"AURORA_LAB_{scope.upper()}_TOKEN", "")
              for scope in ("science", "memory")}
    corpus = load_corpus(args.research_source) if args.research_source else None
    if corpus is not None:
        tokens["research"] = os.environ.get("AURORA_LAB_RESEARCH_TOKEN", "")
    with LabServer(args.port, tokens, SkillStore(args.database), corpus) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()
