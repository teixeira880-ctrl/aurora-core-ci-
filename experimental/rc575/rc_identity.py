"""Local operator identities, expiring credentials and scoped permissions."""
import argparse
import getpass
import hashlib
import json
import re
import sqlite3
import sys
import time
import uuid
from contextlib import closing
from dataclasses import asdict, dataclass
from pathlib import Path

SCOPES = frozenset({"project", "science", "research", "memory", "chat", "agents", "code"})
TOKEN = re.compile(r"[A-Za-z0-9_-]{43}")
HANDLE = re.compile(r"[a-z][a-z0-9_-]{0,39}")
MAX_TTL = 30 * 24 * 60 * 60
SCHEMA = """
CREATE TABLE IF NOT EXISTS identities (
    id TEXT PRIMARY KEY, handle TEXT NOT NULL UNIQUE, scopes TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS credentials (
    digest TEXT PRIMARY KEY, identity TEXT NOT NULL REFERENCES identities(id),
    expires INTEGER NOT NULL, revoked INTEGER
);
CREATE INDEX IF NOT EXISTS credential_owner ON credentials(identity, revoked);
"""


@dataclass(frozen=True)
class Identity:
    id: str
    handle: str
    scopes: tuple

    def to_dict(self):
        return asdict(self)


def token_digest(token):
    if type(token) is not str or TOKEN.fullmatch(token) is None:
        raise ValueError("use a 32-byte random credential encoded as unpadded base64url")
    return hashlib.sha256(token.encode("ascii")).hexdigest()


class IdentityStore:
    def __init__(self, path):
        self.path = path
        with closing(self.connect()) as conn:
            conn.executescript(SCHEMA)

    def connect(self):
        conn = sqlite3.connect(self.path, timeout=5)
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def add(self, handle, scopes, token, *, ttl=86400):
        if type(handle) is not str or HANDLE.fullmatch(handle) is None:
            raise ValueError("invalid operator handle")
        scopes = tuple(sorted(set(scopes)))
        if not scopes or not set(scopes) <= SCOPES:
            raise ValueError("invalid operator scopes")
        digest, expires = self._credential(token, ttl)
        identity = Identity(uuid.uuid4().hex, handle, scopes)
        with closing(self.connect()) as conn, conn:
            conn.execute("INSERT INTO identities VALUES (?, ?, ?)",
                         (identity.id, handle, json.dumps(scopes)))
            conn.execute("INSERT INTO credentials VALUES (?, ?, ?, NULL)",
                         (digest, identity.id, expires))
        return identity

    def _credential(self, token, ttl):
        if type(ttl) is not int or not 1 <= ttl <= MAX_TTL:
            raise ValueError("credential expiry must be within 30 days")
        return token_digest(token), int(time.time()) + ttl

    def rotate(self, handle, token, *, ttl=86400):
        digest, expires = self._credential(token, ttl)
        with closing(self.connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")
            row = conn.execute("SELECT id FROM identities WHERE handle = ?", (handle,)).fetchone()
            if row is None:
                raise KeyError(handle)
            conn.execute("UPDATE credentials SET revoked = ? WHERE identity = ? AND revoked IS NULL",
                         (int(time.time()), row[0]))
            conn.execute("INSERT INTO credentials VALUES (?, ?, ?, NULL)", (digest, row[0], expires))

    def revoke(self, handle):
        with closing(self.connect()) as conn, conn:
            result = conn.execute(
                "UPDATE credentials SET revoked = ? WHERE revoked IS NULL AND identity = "
                "(SELECT id FROM identities WHERE handle = ?)", (int(time.time()), handle),
            )
        return result.rowcount > 0

    def authenticate(self, token):
        try:
            digest = token_digest(token)
        except ValueError:
            return None
        with closing(self.connect()) as conn:
            row = conn.execute(
                "SELECT i.id, i.handle, i.scopes FROM credentials c JOIN identities i ON i.id = c.identity "
                "WHERE c.digest = ? AND c.revoked IS NULL AND c.expires > ?",
                (digest, int(time.time())),
            ).fetchone()
        return Identity(row[0], row[1], tuple(json.loads(row[2]))) if row else None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("database", type=Path)
    subcommands = parser.add_subparsers(dest="command", required=True)
    for command in ("add", "rotate", "revoke"):
        subparser = subcommands.add_parser(command)
        subparser.add_argument("handle")
        if command in ("add", "rotate"):
            subparser.add_argument("--ttl", type=int, default=86400)
        if command == "add":
            subparser.add_argument("--scope", action="append", choices=sorted(SCOPES), required=True)
    args = parser.parse_args()
    args.database.parent.mkdir(parents=True, exist_ok=True)
    store = IdentityStore(args.database)
    if args.command == "revoke":
        print(json.dumps({"revoked": store.revoke(args.handle)}))
        return
    token = (getpass.getpass("Credencial local (entrada oculta): ") if sys.stdin.isatty()
             else sys.stdin.readline(128).strip())
    if args.command == "add":
        print(json.dumps(store.add(args.handle, args.scope, token, ttl=args.ttl).to_dict()))
    else:
        store.rotate(args.handle, token, ttl=args.ttl)
        print(json.dumps({"rotated": True}))


if __name__ == "__main__":
    main()
