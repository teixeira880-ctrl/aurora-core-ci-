"""Local HTTP and SQLite host for the generated equipment-lending project."""
import argparse
import os
import re
import sqlite3
from http.server import HTTPServer
from pathlib import Path

from rc58_api import LabHandler
from rc_project import GuestProject, ProjectRejected, ProjectStore

CATALOG = {"camera": 1, "tripod": 2}


def label(text):
    return type(text) is str and bool(text.strip()) and len(text) <= 40


def validate_state(state):
    if (type(state) is not dict or set(state) != {"items", "loans"}
            or state["items"] != CATALOG
            or any(type(value) is not int for value in state["items"].values())
            or type(state["loans"]) is not dict):
        raise ValueError("invalid inventory or loans")
    counts = dict.fromkeys(CATALOG, 0)
    for identifier, loan in state["loans"].items():
        if (not label(identifier) or type(loan) is not dict or set(loan) != {"sku", "borrower"}
                or not label(loan["sku"]) or loan["sku"] not in CATALOG or not label(loan["borrower"])):
            raise ValueError("invalid loan")
        counts[loan["sku"]] += 1
        if counts[loan["sku"]] > CATALOG[loan["sku"]]:
            raise ValueError("inventory capacity exceeded")


def validate_transition(before, after, action):
    operation = action.get("op")
    identifier = action.get("id")
    if not label(identifier):
        raise ValueError("invalid loan identifier")
    old, new = before["loans"], after["loans"]
    if operation == "checkout":
        if (set(action) != {"op", "id", "sku", "borrower"}
                or identifier in old or set(new) != set(old) | {identifier}
                or new[identifier] != {"sku": action["sku"], "borrower": action["borrower"]}
                or any(old[key] != new[key] for key in old)):
            raise ValueError("invalid checkout state change")
    elif operation == "return":
        if (set(action) != {"op", "id"} or identifier not in old
                or set(new) != set(old) - {identifier}
                or any(old[key] != new[key] for key in new)):
            raise ValueError("invalid return state change")
    else:
        raise ValueError("unsupported operation")

def open_store(project_folder, database):
    modules = {}
    names = ("primitives", "policy", "app") if (project_folder / "primitives.py").is_file() else ("policy", "app")
    for name in names:
        with (project_folder / f"{name}.py").open("rb") as file:
            modules[name] = file.read(6001).decode("utf-8-sig")
    guest = GuestProject(modules)
    return ProjectStore(database, guest, {"items": CATALOG, "loans": {}}, validate_state,
                        validate_transition=validate_transition)


class LendingServer(HTTPServer):
    def __init__(self, port, store, token):
        if not re.fullmatch(r"[!-~]{24,256}", token):
            raise ValueError("provide a printable token with at least 24 characters")
        self.lending_store = store
        self.tokens = {"project": f"Bearer {token}".encode("ascii")}
        super().__init__(("127.0.0.1", port), LendingHandler)

    def get_request(self):
        client, address = super().get_request()
        client.settimeout(4)
        return client, address


class LendingHandler(LabHandler):
    def do_GET(self):
        if not self.check_origin():
            return
        if self.path != "/v1/state":
            self.send_json(404, {"error": "not found"})
        elif self.authorized("project"):
            try:
                result = self.lending_store().snapshot()
            except (ValueError, sqlite3.Error):
                self.send_json(503, {"error": "project unavailable"})
            else:
                self.send_json(200, result)

    def do_POST(self):
        if not self.check_origin():
            return
        if self.path != "/v1/actions":
            self.send_json(404, {"error": "not found"})
            return
        if not self.authorized("project"):
            return
        try:
            request = self.read_json()
            if set(request) != {"revision", "action"}:
                raise ValueError("invalid request envelope")
            status, response = self.lending_store().apply(request["revision"], request["action"])
        except ProjectRejected:
            self.send_json(502, {"error": "generated application rejected"})
        except OverflowError:
            self.send_json(413, {"error": "body exceeds limit"})
        except (TimeoutError, TypeError, ValueError, RecursionError):
            self.send_json(400, {"error": "invalid action"})
        except sqlite3.Error:
            self.send_json(503, {"error": "project unavailable"})
        else:
            self.send_json(status, response)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("project", type=Path)
    parser.add_argument("database", type=Path)
    parser.add_argument("--port", type=int, default=8766)
    args = parser.parse_args()
    with LendingServer(args.port, open_store(args.project, args.database),
                       os.environ.get("AURORA_LENDING_TOKEN", "")) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()
