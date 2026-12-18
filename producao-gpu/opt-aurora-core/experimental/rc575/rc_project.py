"""Run generated Python application modules inside WASI and persist typed state."""
import ast
import hashlib
import json
import re
import sqlite3
from contextlib import closing

from rc575_sandbox import run_guest
from rc576_memory import canonical
from rc58_api import object_pairs

HARNESS = """
import json as _json
import sys as _sys
import types as _types
for _name, _source in _modules:
    _module = _types.ModuleType(_name)
    _sys.modules[_name] = _module
    exec(compile(_source, _name + '.py', 'exec'), _module.__dict__)
print(_json.dumps(_sys.modules['app'].handle(_state, _action), allow_nan=False))
"""


class ProjectRejected(ValueError):
    pass


class GuestProject:
    def __init__(self, modules):
        self.modules = tuple(modules.items())
        if not 1 <= len(self.modules) <= 4 or self.modules[-1][0] != "app":
            raise ValueError("specify one to four modules in dependency order, ending in app")
        for name, source in self.modules:
            if (not re.fullmatch(r"[a-z][a-z0-9_]{0,30}", name)
                    or name in {"json", "sys", "types"}
                    or not isinstance(source, str) or len(source.encode()) > 6000):
                raise ValueError("invalid project module")
            ast.parse(source, filename=f"{name}.py")
        self.identifier = hashlib.sha256(canonical(self.modules).encode()).hexdigest()

    def run(self, state, action):
        arguments = f"_modules = {self.modules!r}\n_state = {state!r}\n_action = {action!r}\n"
        try:
            execution = run_guest(arguments + HARNESS)
            if execution["exit_code"] != 0:
                raise ProjectRejected("application could not complete its action")
            result = json.loads(execution["stdout"], object_pairs_hook=object_pairs)
            if type(result) is not dict or set(result) != {"status", "state", "data"}:
                raise ProjectRejected("invalid application response fields")
            status = result["status"]
            if (type(status) is not int or status not in (200, 201, 400, 404, 409)
                    or type(result["state"]) is not dict or type(result["data"]) is not dict):
                raise ProjectRejected("invalid application response types")
            canonical(result)
        except (ValueError, RecursionError, UnicodeError) as error:
            raise ProjectRejected("application reply rejected") from error
        return result


class ProjectStore:
    def __init__(self, path, project, initial, validate_state, *, validate_transition=None):
        self.path = path
        self.project = project
        self.validate_state = validate_state
        self.validate_transition = validate_transition
        self.validate_state(initial)
        with closing(sqlite3.connect(path)) as database, database:
            database.execute("""
                CREATE TABLE IF NOT EXISTS project_state (
                    slot INTEGER PRIMARY KEY CHECK(slot = 1),
                    project TEXT NOT NULL, revision INTEGER NOT NULL, state TEXT NOT NULL
                )
            """)
            database.execute("INSERT OR IGNORE INTO project_state VALUES (1, ?, 0, ?)",
                             (project.identifier, canonical(initial)))
            self._read(database)

    def _read(self, database):
        project, revision, state = database.execute(
            "SELECT project, revision, state FROM project_state WHERE slot = 1"
        ).fetchone()
        if project != self.project.identifier:
            raise ValueError("database was initialized with a different project revision")
        return revision, json.loads(state)

    def snapshot(self):
        with closing(sqlite3.connect(self.path)) as database:
            revision, state = self._read(database)
        return {"revision": revision, "state": state}

    def apply(self, revision, action):
        if type(revision) is not int or revision < 0 or type(action) is not dict:
            raise ValueError("invalid action or revision")
        if len(canonical(action).encode()) > 4096:
            raise ValueError("action exceeds application limit")
        with closing(sqlite3.connect(self.path)) as database, database:
            database.execute("BEGIN IMMEDIATE")
            current, state = self._read(database)
            if current != revision:
                return 409, {"revision": current, "data": {"error": "stale revision"}}
            output = self.project.run(state, action)
            status = output["status"]
            if status < 300:
                try:
                    self.validate_state(output["state"])
                    if self.validate_transition is not None:
                        self.validate_transition(state, output["state"], action)
                except (TypeError, ValueError) as error:
                    raise ProjectRejected("invalid state transition") from error
                current += 1
                database.execute(
                    "UPDATE project_state SET revision = ?, state = ? WHERE slot = 1",
                    (current, canonical(output["state"])),
                )
            elif canonical(output["state"]) != canonical(state):
                raise ProjectRejected("error response attempted to change state")
            return status, {"revision": current, "data": output["data"]}
