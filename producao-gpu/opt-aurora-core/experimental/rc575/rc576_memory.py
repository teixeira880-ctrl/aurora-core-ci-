"""Transactional registry for validated local programming skills."""
import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import datetime, timezone

from rc575_contracts import check, pack, validate_entry
from rc575_sandbox import PYTHON_DIGEST

SCHEMA = """
CREATE TABLE IF NOT EXISTS skills (
    id TEXT PRIMARY KEY,
    entry TEXT NOT NULL,
    evidence TEXT NOT NULL,
    admitted_at TEXT NOT NULL,
    revoked_at TEXT,
    revocation_reason TEXT
);
CREATE INDEX IF NOT EXISTS skills_entry ON skills(entry, revoked_at);
"""


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def utc_now():
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class Admission:
    identifier: str
    entry: str
    evidence: dict
    admitted_at: str
    revoked_at: str | None
    revocation_reason: str | None

    def as_dict(self):
        return asdict(self)


class SkillStore:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(self.path)) as conn:
            conn.executescript(SCHEMA)

    def admit(self, source, entry, cases, *, provenance, verifier):
        """Revalidate code and atomically store it with the evidence used."""
        cases = tuple(cases)
        if not cases or not verifier.strip() or not provenance.strip():
            raise ValueError("A contract, verifier revision and provenance are required")
        if not validate_entry(source, entry):
            raise ValueError("Missing skill entry")
        for case in cases:
            failure = check(source, entry, case)
            if failure is not None:
                raise ValueError(f"{entry}: {failure['requirement']}: {failure['issue']}")
        evidence = {
            "entry": entry,
            "source": source,
            "source_sha256": hashlib.sha256(source.encode()).hexdigest(),
            "verifier": verifier,
            "python_wasi_sha256": PYTHON_DIGEST,
            "provenance": provenance,
            "checks": [
                {"requirement": case.requirement, "input": pack(case.values),
                 "extra": pack(case.extra), "expected": pack(case.expected),
                 "one_pass": case.one_pass, "passed": True}
                for case in cases
            ],
        }
        serialized = canonical(evidence)
        identifier = hashlib.sha256(serialized.encode()).hexdigest()
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute(
                "INSERT INTO skills(id, entry, evidence, admitted_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(id) DO NOTHING",
                (identifier, entry, serialized, utc_now()),
            )
        return identifier

    def retrieve(self, identifier, *, include_revoked=False):
        with closing(sqlite3.connect(self.path)) as conn:
            row = conn.execute(
                "SELECT id, entry, evidence, admitted_at, revoked_at, revocation_reason "
                "FROM skills WHERE id = ? AND (revoked_at IS NULL OR ?)",
                (identifier, include_revoked),
            ).fetchone()
        if row is None:
            return None
        stored_id, entry, evidence, admitted_at, revoked_at, reason = row
        if hashlib.sha256(evidence.encode()).hexdigest() != stored_id:
            raise ValueError("Stored skill evidence checksum mismatch")
        parsed = json.loads(evidence)
        if parsed["entry"] != entry:
            raise ValueError("Stored skill entry mismatch")
        return Admission(stored_id, entry, parsed, admitted_at, revoked_at, reason)

    def find(self, entry):
        with closing(sqlite3.connect(self.path)) as conn:
            identifiers = conn.execute(
                "SELECT id FROM skills WHERE entry = ? AND revoked_at IS NULL "
                "ORDER BY admitted_at DESC, id", (entry,)
            ).fetchall()
        return [record for (identifier,) in identifiers
                if (record := self.retrieve(identifier)) is not None]

    def revalidate(self, identifier, cases):
        record = self.retrieve(identifier)
        if record is None:
            raise KeyError(identifier)
        cases = tuple(cases)
        if not cases:
            raise ValueError("A revalidation contract is required")
        return [failure for case in cases
                if (failure := check(record.evidence["source"], record.entry, case)) is not None]

    def revoke(self, identifier, reason):
        if not reason.strip():
            raise ValueError("A revocation reason is required")
        with closing(sqlite3.connect(self.path)) as conn, conn:
            result = conn.execute(
                "UPDATE skills SET revoked_at = ?, revocation_reason = ? "
                "WHERE id = ? AND revoked_at IS NULL", (utc_now(), reason, identifier)
            )
            return result.rowcount == 1
