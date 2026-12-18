import argparse
import json
import subprocess
from pathlib import Path

from rc_ocr import executable, extract

CASES = (
    ("label", (90, 125, 485, 220), "line", ["BATCH", "K7M4"]),
    ("table_row", (98, 249, 530, 300), "line", ["Iris", "27"]),
    ("blank", None, "block", []),
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("fixtures", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    version = subprocess.run([executable(), "--version"], capture_output=True,
                             text=True, timeout=5, check=True).stdout.splitlines()[0]
    rows = {}
    for case, crop, layout, expected in CASES:
        name = "table" if case == "table_row" else case
        raw = (args.fixtures / f"{name}.png").read_bytes()
        observation = extract(raw, crop=crop, layout=layout)
        rows[case] = {"expected": expected, "observation": observation,
                      "passed": [word["text"] for word in observation["words"]] == expected}
    report = {"engine_version": version, "passed": sum(row["passed"] for row in rows.values()),
              "total": len(rows), "results": rows}
    with args.report.open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2)
        file.write("\n")
    print(f"{report['passed']}/{report['total']}")
    return int(report["passed"] != report["total"])


if __name__ == "__main__":
    raise SystemExit(main())
