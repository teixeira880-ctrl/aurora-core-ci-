"""Durable execution of bounded, explicitly authorized local plans."""
import json
import re
import sqlite3
import time
import uuid
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass

from rc576_memory import canonical, utc_now

MAX_STEPS = 8
MAX_PLAN_BYTES = 16_384
MAX_RESULT_BYTES = 32_768
MAX_TOOL_ATTEMPTS = 2
DELEGATE_TOOLS = {
    "scientist": frozenset({"science_exact", "science_bounded"}),
    "researcher": frozenset({"research_search"}),
    "librarian": frozenset({"skill_read"}),
}
IDENTIFIER = re.compile(r"[a-z][a-z0-9_]{0,47}")
SCHEMA = """
CREATE TABLE IF NOT EXISTS plans (
    id TEXT PRIMARY KEY, owner TEXT NOT NULL, definition TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    sequence INTEGER PRIMARY KEY, plan TEXT NOT NULL REFERENCES plans(id),
    step TEXT, kind TEXT NOT NULL, detail TEXT NOT NULL, created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS plan_events ON events(plan, sequence);
"""


@dataclass(frozen=True)
class Tool:
    scope: str
    run: Callable[[dict], dict]


def name(value):
    return type(value) is str and IDENTIFIER.fullmatch(value) is not None


def validate(plan, tools):
    if type(plan) is not dict or set(plan) not in ({"goal", "steps"}, {"goal", "steps", "delegations"}):
        raise ValueError("invalid plan fields")
    if type(plan["goal"]) is not str or not 1 <= len(plan["goal"].strip()) <= 500:
        raise ValueError("invalid goal")
    steps = plan["steps"]
    if type(steps) is not list or not 1 <= len(steps) <= MAX_STEPS:
        raise ValueError("invalid plan length")
    seen = set()
    for step in steps:
        if type(step) is not dict or set(step) != {"id", "tool", "arguments"}:
            raise ValueError("invalid step fields")
        entry, tool, args = step["id"], step["tool"], step["arguments"]
        if not name(entry) or entry in seen or not name(tool) or tool not in tools:
            raise ValueError("invalid step identifier or tool")
        if type(args) is not dict or len(args) > 12 or not all(name(key) for key in args):
            raise ValueError("invalid tool arguments")
        for value in args.values():
            if type(value) is dict:
                if (set(value) != {"from_step", "field"} or not name(value["from_step"])
                        or value["from_step"] not in seen or not name(value["field"])):
                    raise ValueError("invalid step reference")
            elif type(value) not in (str, int, float, list, bool, type(None)):
                raise ValueError("invalid argument value")
        seen.add(entry)
    if "delegations" in plan:
        validate_delegations(plan)
    try:
        encoded = canonical(plan)
    except (RecursionError, TypeError, UnicodeError, ValueError) as error:
        raise ValueError("invalid plan JSON") from error
    if len(encoded.encode("utf-8")) > MAX_PLAN_BYTES:
        raise ValueError("plan exceeds size limit")
    return encoded


def validate_delegations(plan):
    groups = plan["delegations"]
    if type(groups) is not list or not 2 <= len(groups) <= len(DELEGATE_TOOLS):
        raise ValueError("invalid team size")
    used_roles, ordered_steps = set(), []
    tools_by_step = {step["id"]: step["tool"] for step in plan["steps"]}
    for group in groups:
        if type(group) is not dict or set(group) != {"role", "goal", "steps"}:
            raise ValueError("invalid delegation")
        role, goal, entries = group["role"], group["goal"], group["steps"]
        if not name(role) or role not in DELEGATE_TOOLS or role in used_roles:
            raise ValueError("invalid or duplicate specialist")
        if type(goal) is not str or not 1 <= len(goal.strip()) <= 500:
            raise ValueError("invalid specialist goal")
        if type(entries) is not list or not entries or len(entries) > MAX_STEPS:
            raise ValueError("invalid delegated steps")
        for entry in entries:
            if not name(entry) or tools_by_step.get(entry) not in DELEGATE_TOOLS[role]:
                raise ValueError("specialist tool outside capability")
            ordered_steps.append(entry)
        used_roles.add(role)
    if ordered_steps != [step["id"] for step in plan["steps"]]:
        raise ValueError("delegations must partition steps in execution order")


def record(conn, identifier, kind, detail, step=None):
    conn.execute(
        "INSERT INTO events(plan, step, kind, detail, created_at) VALUES (?, ?, ?, ?, ?)",
        (identifier, step, kind, canonical(detail), utc_now()),
    )


class PlanExecutor:
    def __init__(self, path, tools):
        self.path = path
        self.tools = dict(tools)
        with closing(self.connect()) as conn:
            conn.executescript(SCHEMA)

    def connect(self):
        conn = sqlite3.connect(self.path, timeout=5)
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def submit(self, owner, plan, scopes):
        if not name(owner):
            raise ValueError("invalid owner")
        encoded = validate(plan, self.tools)
        self.authorize(json.loads(encoded), scopes)
        identifier = uuid.uuid4().hex
        with closing(self.connect()) as conn, conn:
            conn.execute("INSERT INTO plans VALUES (?, ?, ?)", (identifier, owner, encoded))
            record(conn, identifier, "created", {"steps": len(plan["steps"])})
        return identifier

    def authorize(self, plan, scopes):
        if "delegations" in plan:
            validate_delegations(plan)
        for step in plan["steps"]:
            tool = self.tools.get(step["tool"])
            if tool is None or tool.scope not in scopes:
                raise PermissionError("tool scope is unavailable")

    def load(self, conn, identifier, owner):
        row = conn.execute("SELECT definition FROM plans WHERE id = ? AND owner = ?",
                           (identifier, owner)).fetchone()
        if row is None:
            raise KeyError(identifier)
        items = conn.execute(
            "SELECT step, kind, detail, created_at FROM events WHERE plan = ? ORDER BY sequence",
            (identifier,),
        )
        events = [dict(step=step, kind=kind, detail=json.loads(detail), at=at)
                  for step, kind, detail, at in items]
        return json.loads(row[0]), events

    def inspect(self, identifier, owner, scopes):
        with closing(self.connect()) as conn:
            conn.execute("BEGIN")
            plan, events = self.load(conn, identifier, owner)
            self.authorize(plan, scopes)
            return {"plan": plan, "events": events}

    def advance(self, identifier, owner, scopes, *, max_steps=MAX_STEPS):
        if type(max_steps) is not int or not 1 <= max_steps <= MAX_STEPS:
            raise ValueError("invalid step budget")
        deadline = time.monotonic() + 5
        for _ in range(max_steps):
            if time.monotonic() >= deadline or not self._step(identifier, owner, scopes):
                break
        return self.inspect(identifier, owner, scopes)

    def _step(self, identifier, owner, scopes):
        # Tools are bounded and read-only. One transaction serializes execution and
        # its journal entry. An interrupted read may be repeated after rollback.
        with closing(self.connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            plan, events = self.load(conn, identifier, owner)
            self.authorize(plan, scopes)
            if events[-1]["kind"] in {"completed", "stopped"}:
                return False
            completed = {event["step"]: event["detail"] for event in events
                         if event["kind"] == "result"}
            step = next((step for step in plan["steps"] if step["id"] not in completed), None)
            if step is None:
                record(conn, identifier, "completed", {})
                return False
            entry = step["id"]
            try:
                args = {key: completed[value["from_step"]][value["field"]]
                        if type(value) is dict else value
                        for key, value in step["arguments"].items()}
                result = self.tools[step["tool"]].run(args)
                if type(result) is not dict or len(canonical(result).encode()) > MAX_RESULT_BYTES:
                    raise ValueError("invalid tool result")
            except (KeyError, TypeError, ValueError, UnicodeError, RecursionError, ZeroDivisionError):
                record(conn, identifier, "stopped", {"reason": "invalid_tool_contract"}, entry)
                return False
            except (OSError, sqlite3.OperationalError):
                failed_attempts = sum(event["step"] == entry and event["kind"] == "retryable_error"
                                      for event in events)
                if failed_attempts + 1 >= MAX_TOOL_ATTEMPTS:
                    record(conn, identifier, "stopped", {"reason": "retry_budget_exhausted"}, entry)
                else:
                    record(conn, identifier, "retryable_error", {"reason": "tool_unavailable"}, entry)
                return False
            if result.get("status") in ("abstained", "not_found"):
                record(conn, identifier, "stopped", result, entry)
                return False
            record(conn, identifier, "result", result, entry)
            if len(completed) + 1 == len(plan["steps"]):
                record(conn, identifier, "completed", {})
                return False
            return True
