"""Workspace-local drafts and evidence for bounded pure Python contracts."""
import hashlib
import json
import keyword
import math
import re
import sqlite3
import uuid
from contextlib import closing

from rc575_contracts import Case, check, validate_entry
from rc575_generate import generate
from rc575_sandbox import PYTHON_DIGEST
from rc576_memory import canonical, utc_now
from rc_conversation import ConversationFull, CredentialChanged

MODEL = "qwen3:4b-instruct-2507-q4_K_M"
MAX_DRAFTS = 40
DRAFT_ID = re.compile(r"[a-f0-9]{32}")
ENTRY = re.compile(r"[a-zA-Z_][a-zA-Z_0-9]{0,47}")


def supported(value, depth=0):
    if depth > 6:
        return False
    if type(value) is list:
        return len(value) <= 64 and all(supported(item, depth + 1) for item in value)
    if type(value) is str:
        return len(value) <= 256
    if type(value) is int:
        return value.bit_length() <= 63
    if type(value) is float:
        return math.isfinite(value)
    return type(value) in (bool, type(None))


def load_cases(raw):
    if type(raw) is not list or not 1 <= len(raw) <= 8:
        raise ValueError("provide one to eight contract cases")
    cases = []
    for case in raw:
        if type(case) is not dict or not {"label", "input", "expected"} <= set(case) <= {
            "label", "input", "expected", "one_pass", "extra"
        }:
            raise ValueError("invalid test case fields")
        label, values, expected = case["label"], case["input"], case["expected"]
        extra, one_pass = case.get("extra", []), case.get("one_pass", False)
        if (type(label) is not str or not 1 <= len(label.strip()) <= 80
                or type(values) is not list or not supported(values)
                or type(extra) is not list or len(extra) > 4 or not supported(extra)
                or type(one_pass) is not bool or not supported(expected)):
            raise ValueError("invalid test case")
        cases.append(Case(label.strip(), values, expected, tuple(extra), one_pass))
    if len(canonical(raw).encode()) > 6000:
        raise ValueError("contract exceeds data budget")
    return cases


class CodeLab:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS drafts (
                    id TEXT PRIMARY KEY, parent TEXT REFERENCES drafts(id),
                    task TEXT NOT NULL, entry TEXT NOT NULL, source TEXT NOT NULL,
                    cases TEXT NOT NULL, evidence TEXT NOT NULL, created_at TEXT NOT NULL
                )
            """)

    def retrieve(self, identifier):
        if type(identifier) is not str or not DRAFT_ID.fullmatch(identifier):
            raise ValueError("invalid draft identifier")
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute(
                "SELECT id, parent, task, entry, source, cases, evidence, created_at "
                "FROM drafts WHERE id = ?", (identifier,),
            ).fetchone()
        if row is None:
            raise KeyError(identifier)
        identifier, parent, task, entry, source, cases, evidence, recorded = row
        proof = json.loads(evidence)
        if hashlib.sha256(source.encode()).hexdigest() != proof["source_sha256"]:
            raise OSError("stored draft checksum mismatch")
        return dict(id=identifier, parent=parent, task=task, entry=entry, source=source,
                    cases=json.loads(cases), evidence=proof, created_at=recorded)

    def create(self, task, entry, raw_cases, authorized, *, parent=None):
        if (type(task) is not str or not 1 <= len(task.strip()) <= 1200
                or type(entry) is not str or not ENTRY.fullmatch(entry) or keyword.iskeyword(entry)):
            raise ValueError("invalid programming task or function name")
        cases = load_cases(raw_cases)
        with closing(sqlite3.connect(self.path)) as db:
            if db.execute("SELECT COUNT(*) FROM drafts").fetchone()[0] >= MAX_DRAFTS:
                raise ConversationFull("draft storage limit reached")
        prompt = (
            f"{task.strip()}\nImplement a pure Python function called {entry}. "
            "Its first argument receives the input specified by the task. "
            "Do not use files, network, or external services. Return the result without printing."
        )
        if parent is not None:
            # Expected values and concrete test inputs never enter model prompts.
            issues = sorted({row["issue"] for row in parent["evidence"]["results"] if row["issue"]})
            prompt += "\nObserved failure categories: " + ", ".join(issues)
            prompt += "\nWrite a fresh implementation directly from the task contract."
        try:
            source = generate(prompt, model=MODEL, timeout=70)
            has_entry = validate_entry(source, entry)
        except (ValueError, SyntaxError, RecursionError) as error:
            raise OSError("local model did not return valid Python") from error
        evaluations = []
        for case in cases:
            failure = check(source, entry, case) if has_entry else {"issue": "missing top-level function"}
            evaluations.append(dict(label=case.requirement, passed=failure is None,
                                    issue=failure["issue"] if failure else None))
        evidence = dict(
            model=MODEL, runtime_sha256=PYTHON_DIGEST,
            source_sha256=hashlib.sha256(source.encode()).hexdigest(),
            passed=sum(row["passed"] for row in evaluations), total=len(evaluations),
            results=evaluations,
        )
        identifier = uuid.uuid4().hex
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT COUNT(*) FROM drafts").fetchone()[0] >= MAX_DRAFTS:
                raise ConversationFull("draft storage limit reached")
            if not authorized():
                raise CredentialChanged
            db.execute("INSERT INTO drafts VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                       (identifier, parent["id"] if parent else None, task, entry, source,
                        canonical(raw_cases), canonical(evidence), utc_now()))
        return self.retrieve(identifier)

    def repair(self, identifier, authorized):
        original = self.retrieve(identifier)
        if original["evidence"]["passed"] == original["evidence"]["total"]:
            raise ValueError("the selected draft has already passed these cases")
        return self.create(original["task"], original["entry"], original["cases"],
                           authorized, parent=original)
