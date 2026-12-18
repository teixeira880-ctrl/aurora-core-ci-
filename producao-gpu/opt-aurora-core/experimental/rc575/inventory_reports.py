"""Inventory experiment reports using metadata and hashes."""
import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("project", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    root = args.project / "learning" / "evaluations"
    rows = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix not in (".json", ".jsonl"):
            continue
        raw = path.read_bytes()
        row = dict(path=path.relative_to(root).as_posix(), bytes=len(raw),
                   sha256=hashlib.sha256(raw).hexdigest())
        try:
            if path.suffix == ".jsonl":
                row["records"] = sum(
                    1 for line in raw.decode("utf-8-sig").splitlines()
                    if line.strip() and json.loads(line) is not None
                )
            else:
                report = json.loads(raw.decode("utf-8-sig"))
                if isinstance(report, dict) and isinstance(report.get("state"), str):
                    row["state"] = report["state"]
            row["valid_json"] = True
        except (ValueError, RecursionError):
            row["valid_json"] = False
        rows.append(row)
    summary = dict(
        total=len(rows), invalid=sum(not row["valid_json"] for row in rows),
        states=dict(sorted(Counter(row["state"] for row in rows if "state" in row).items())),
        reports=rows,
    )
    args.output.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print({key: value for key, value in summary.items() if key != "reports"})


if __name__ == "__main__":
    main()
