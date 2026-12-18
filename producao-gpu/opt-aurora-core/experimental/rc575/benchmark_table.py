import argparse
import csv
import hashlib
import io
import json
import random
from fractions import Fraction
from pathlib import Path

from rc_table import analyze


def benchmark(seed):
    rng = random.Random(seed)
    stream = io.StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(["plant", "reading", "notes"])
    reference = {plant: [] for plant in ("Iris", "Tulip", "Fern")}
    locations = {plant: [] for plant in reference}
    next_line = 2
    for index in range(60):
        plant = rng.choice(list(reference))
        cents = rng.randint(-500, 3000)
        note = f"inspection {index}\nsecond line" if index % 7 == 0 else "quoted, item"
        reading = ("-" if cents < 0 else "") + f"{abs(cents) // 100}.{abs(cents) % 100:02d}"
        writer.writerow([plant, reading, note])
        reference[plant].append(cents)
        end = next_line + note.count("\n")
        locations[plant].append([next_line, end])
        next_line = end + 1
    raw = stream.getvalue().encode()
    digest = hashlib.sha256(raw).hexdigest()
    rows = []
    for plant, cents in reference.items():
        answers = {
            "sum": Fraction(sum(cents), 100),
            "minimum": Fraction(min(cents), 100),
            "maximum": Fraction(max(cents), 100),
            "mean": Fraction(sum(cents), 100 * len(cents)),
            "count": len(cents),
        }
        for operation, expected in answers.items():
            value = analyze(raw, operation, "reading", filter_column="plant", equals=plant)
            passed = (value["status"] == "exact" and value["value"] == str(expected)
                      and value["source_sha256"] == digest
                      and value["matched_rows"] == locations[plant])
            rows.append(dict(operation=operation, plant=plant, expected=str(expected),
                             observed=value["value"], matched_count=len(value["matched_rows"]), passed=passed))
    return dict(seed=seed, source_sha256=digest, total=len(rows),
                passed=sum(row["passed"] for row in rows), rows=rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    parser.add_argument("--seed", type=int, default=59120)
    args = parser.parse_args()
    report = benchmark(args.seed)
    with args.report.open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2)
        file.write("\n")
    print(f"{report['passed']}/{report['total']}")
    return int(report["passed"] != report["total"])


if __name__ == "__main__":
    raise SystemExit(main())
