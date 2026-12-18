"""Loopback delivery of Aurora Studio and the existing laboratory APIs."""
import argparse
import os
import re
import sqlite3
import threading
from socketserver import ThreadingMixIn
from pathlib import Path

from rc576_memory import SkillStore
from rc58_api import LabHandler, LabServer, LoopbackServer
from rc_identity import IdentityStore
from rc59_research import load_corpus
from rc_lending_lab import LendingHandler, open_store
from rc_studio_tools import StudioTools

ROOT = Path(__file__).resolve().parent
LENDING_PROJECT = ROOT / "learning/evaluations/lending_reviewed"
ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/studio.css": ("studio.css", "text/css; charset=utf-8"),
    "/studio.js": ("studio.js", "text/javascript; charset=utf-8"),
}


class StudioHandler(StudioTools, LabHandler):
    def authorized(self, scope):
        if not hasattr(self.server, "identities"):
            return super().authorized(scope)
        headers = self.headers.get_all("Authorization", [])
        scheme, _, token = headers[0].partition(" ") if len(headers) == 1 else ("", "", "")
        try:
            self.identity = self.server.identities.authenticate(token) if scheme == "Bearer" else None
        except sqlite3.Error:
            self.send_json(503, {"error": "identity store unavailable"})
            return False
        if self.identity is None:
            self.send_json(401, {"error": "unauthorized"})
            return False
        if scope is not None and scope not in self.identity.scopes:
            self.send_json(403, {"error": "scope unavailable"})
            return False
        return True

    def memory_store(self):
        if not hasattr(self.server, "identities"):
            return super().memory_store()
        return SkillStore(self.server.workspace_file(self.identity.id, "skills.sqlite"))

    def lending_store(self):
        if not hasattr(self.server, "identities"):
            return super().lending_store()
        return open_store(LENDING_PROJECT, self.server.workspace_file(self.identity.id, "lending.sqlite"))


    def do_GET(self):
        path = self.path.partition("?")[0]
        if self.operator_route(path):
            return
        if path in ASSETS:
            if not self.check_origin():
                return
            name, content_type = ASSETS[path]
            body = (ROOT / "studio" / name).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Content-Security-Policy",
                             "default-src 'none'; script-src 'self'; style-src 'self'; "
                             "connect-src 'self'; img-src 'self'; object-src 'none'; "
                             "base-uri 'none'; form-action 'self'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)
        elif path == "/v1/session" and hasattr(self.server, "identities"):
            if self.check_origin() and self.authorized(None):
                self.send_json(200, {"handle": self.identity.handle, "scopes": self.identity.scopes})
        elif path == "/v1/health":
            if self.check_origin():
                mode = "identity" if hasattr(self.server, "identities") else "scope_tokens"
                self.send_json(200, {"status": "ok", "api_version": "v1", "access_mode": mode})
        elif self.path == "/v1/state":
            LendingHandler.do_GET(self)
        else:
            super().do_GET()

    def do_POST(self):
        if self.operator_route(self.path.partition("?")[0], post=True):
            return
        if self.path == "/v1/actions":
            LendingHandler.do_POST(self)
        else:
            super().do_POST()


class StudioServer(LabServer):
    def __init__(self, port, tokens, skills, corpus, lending):
        shared = dict(tokens)
        project = shared.pop("project", "")
        if not re.fullmatch(r"[!-~]{24,256}", project) or project in shared.values():
            raise ValueError("the project scope needs its own printable token")
        self.lending_store = lending
        super().__init__(port, shared, skills, corpus, handler=StudioHandler)
        self.tokens["project"] = f"Bearer {project}".encode("ascii")


class WorkspaceStudioServer(ThreadingMixIn, LoopbackServer):
    daemon_threads = True

    def __init__(self, port, identities, workspace, corpus):
        workspace.mkdir(parents=True, exist_ok=True)
        self.workspace = workspace.resolve()
        self.identities = identities
        self.inference_slot = threading.Lock()
        self.connections = threading.BoundedSemaphore(8)
        self.corpus = corpus
        super().__init__(port, StudioHandler)

    def process_request(self, request, address):
        if not self.connections.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except BaseException:
            self.connections.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.connections.release()

    def workspace_file(self, identifier, filename):
        if not re.fullmatch(r"[a-f0-9]{32}", identifier):
            raise ValueError("invalid workspace identifier")
        directory = self.workspace / identifier
        if directory.resolve() != directory:
            raise ValueError("workspace must remain within its configured location")
        directory.mkdir(exist_ok=True)
        file = directory / filename
        if file.resolve() != file:
            raise ValueError("workspace file must remain within its configured location")
        return file

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8767)
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--skills-db", type=Path)
    parser.add_argument("--identities", type=Path)
    args = parser.parse_args()
    args.state_dir.mkdir(parents=True, exist_ok=True)
    corpus = load_corpus([ROOT / "AURORA_MASTER_ROADMAP.md", ROOT / "AURORA_CURRENT_STATE.md"])
    if args.identities:
        if args.skills_db:
            parser.error("--skills-db is only supported in single-operator mode")
        if not args.identities.is_file():
            parser.error("provision the local identity database first")
        server = WorkspaceStudioServer(args.port, IdentityStore(args.identities),
                                       args.state_dir / "workspaces", corpus)
    else:
        tokens = {scope: os.environ.get(f"AURORA_LAB_{scope.upper()}_TOKEN", "")
                  for scope in ("science", "memory", "research", "project")}
        skills = SkillStore(args.skills_db or args.state_dir / "skills.sqlite")
        lending = open_store(LENDING_PROJECT, args.state_dir / "lending.sqlite")
        server = StudioServer(args.port, tokens, skills, corpus, lending)
    with server:
        print(f"Aurora Studio  http://127.0.0.1:{server.server_port}/", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
