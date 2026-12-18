"""Snapshot and restore local workspace databases without copying credentials."""
import argparse
import hashlib
import json
import re
import shutil
import sqlite3
import tempfile
import time
from contextlib import closing
from pathlib import Path

DATABASES = ("lending.sqlite", "skills.sqlite", "conversation.sqlite", "plans.sqlite", "code.sqlite")
MAX_BYTES = 32 * 1024**2
MANIFEST = "workspace-backup.json"


def validate_id(identifier):
    if not isinstance(identifier, str) or re.fullmatch(r"[a-f0-9]{32}", identifier) is None:
        raise ValueError("invalid workspace identifier")


def child(directory, filename):
    target = directory / filename
    if target.resolve() != target:
        raise ValueError("linked workspace or backup files are unsupported")
    return target


def file_hash(path):
    if not path.is_file() or not 1 <= path.stat().st_size <= MAX_BYTES:
        raise ValueError("unsupported workspace database size")
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def verify_database(conn):
    if conn.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
        raise ValueError("workspace database integrity check failed")


def sqlite_copy(source, destination):
    file_hash(source)
    cutoff = time.monotonic() + 8

    def progress(_status, _remaining, _total):
        if time.monotonic() >= cutoff:
            raise TimeoutError("workspace backup exceeded time limit")

    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True, timeout=1)) as original:
        with closing(sqlite3.connect(destination, timeout=1)) as target:
            original.backup(target, pages=64, progress=progress, sleep=0.05)
            verify_database(target)


def publish(stage, destination):
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    stage.rename(destination)


def snapshot(root, identifier, destination):
    validate_id(identifier)
    source = child(root.resolve(), identifier)
    if not source.is_dir():
        raise FileNotFoundError("workspace does not exist")
    destination = destination.parent.resolve() / destination.name
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temporary:
        stage = Path(temporary) / "snapshot"
        stage.mkdir()
        entries = {}
        for filename in DATABASES:
            original = child(source, filename)
            if original.exists():
                target = stage / filename
                sqlite_copy(original, target)
                entries[filename] = {"sha256": file_hash(target), "bytes": target.stat().st_size}
        if not entries:
            raise ValueError("workspace contains no databases to back up")
        manifest = {"version": 1, "workspace": identifier, "databases": entries}
        (stage / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        publish(stage, destination)
    return manifest


def restore(backup, root, identifier):
    validate_id(identifier)
    backup = backup.resolve()
    with child(backup, MANIFEST).open("rb") as file:
        raw = file.read(4097)
    if len(raw) > 4096:
        raise ValueError("invalid workspace backup manifest size")
    manifest = json.loads(raw)
    if (type(manifest) is not dict or set(manifest) != {"version", "workspace", "databases"}
            or type(manifest["version"]) is not int or manifest["version"] != 1
            or manifest["workspace"] != identifier):
        raise ValueError("backup does not belong to selected workspace")
    entries = manifest["databases"]
    if type(entries) is not dict or not entries or not set(entries) <= set(DATABASES):
        raise ValueError("invalid backup database list")
    root = root.resolve()
    destination = child(root, identifier)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(destination)
    with tempfile.TemporaryDirectory(dir=root) as temporary:
        stage = Path(temporary) / "restore"
        stage.mkdir()
        for filename, evidence in entries.items():
            source = child(backup, filename)
            if (type(evidence) is not dict or set(evidence) != {"sha256", "bytes"}
                    or file_hash(source) != evidence["sha256"]
                    or source.stat().st_size != evidence["bytes"]):
                raise ValueError("backup database checksum or size mismatch")
            target = stage / filename
            shutil.copyfile(source, target)
            if file_hash(target) != evidence["sha256"]:
                raise ValueError("copied workspace database checksum mismatch")
            with closing(sqlite3.connect(target.as_uri() + "?mode=ro", uri=True)) as conn:
                verify_database(conn)
        publish(stage, destination)
    return manifest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=("snapshot", "restore"))
    parser.add_argument("workspace_root", type=Path)
    parser.add_argument("workspace_id")
    parser.add_argument("backup", type=Path)
    args = parser.parse_args()
    if args.operation == "snapshot":
        result = snapshot(args.workspace_root, args.workspace_id, args.backup)
    else:
        result = restore(args.backup, args.workspace_root, args.workspace_id)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
