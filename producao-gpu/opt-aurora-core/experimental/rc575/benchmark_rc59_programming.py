"""Evaluate locally generated code on fresh application contracts."""
import argparse
import hashlib
import json
import random
import time
from pathlib import Path

from rc575_contracts import Case, check, validate_entry
from rc575_generate import generate

MODEL = "qwen3:4b-instruct-2507-q4_K_M"
TASKS = {
    "account_balance": (
        "Implement account_balance(entries). The input is a single-pass iterable of "
        "(account_id, signed_integer_amount) pairs. Return a list of (account_id, balance) "
        "tuples sorted by ascending account_id. Include accounts whose balance becomes zero.",
        lambda rows: [(name, sum(units for key, units in rows if key == name))
                      for name in sorted({key for key, _ in rows})],
        lambda random: [(random.choice("ABCD"), random.randint(-5, 5)) for _ in range(12)],
    ),
    "compress_runs": (
        "Implement compress_runs(events). Given a single-pass iterable of event labels, "
        "return a list of (label, run_length) tuples for adjacent equal labels. Preserve "
        "run order. An empty iterable yields an empty list.",
        lambda rows: list(zip(
            [rows[i] for i in [*starts(rows), len(rows)][:-1]],
            [b - a for a, b in zip(starts(rows), [*starts(rows)[1:], len(rows)])],
        )),
        lambda random: [random.choice("ABC") for _ in range(17)],
    ),
    "inventory_deficits": (
        "Implement inventory_deficits(rows). The input is a single-pass iterable "
        "of (sku, stock, reserve) triples with distinct SKU strings and integer counts. "
        "Return a list of (sku, reserve_minus_stock) tuples only for SKUs below reserve, "
        "ordered by largest deficit first and lexicographic SKU ascending on ties.",
        lambda rows: [(sku, gap) for gap, sku in sorted(
            ((reserve - stock, sku) for sku, stock, reserve in rows if reserve > stock),
            key=lambda row: (-row[0], row[1]))],
        lambda random: [(sku, random.randrange(8), random.randrange(8))
                        for sku in random.sample(list("ABCDEFGH"), 8)],
    ),
}


def starts(values):
    return [i for i in range(len(values)) if i == 0 or values[i - 1] != values[i]]


def replay(directory):
    report = json.loads((directory / "report.json").read_text(encoding="utf-8"))
    random_source = random.Random(report["seed"])
    for entry, (_, oracle, inputs) in TASKS.items():
        cases = [[], *(inputs(random_source) for _ in range(8))]
        previous = report["results"][entry]
        if "source_sha256" not in previous:
            continue
        source = (directory / f"{entry}.py").read_text(encoding="utf-8")
        if hashlib.sha256(source.encode()).hexdigest() != previous["source_sha256"]:
            raise ValueError(f"{entry}: recorded candidate digest mismatch")
        if not validate_entry(source, entry):
            if previous["status"] != "invalid_entry":
                raise ValueError(f"{entry}: recorded entry mismatch")
            continue
        passed = sum(
            check(source, entry, Case(f"case {index}", values, oracle(values))) is None
            for index, values in enumerate(cases)
        )
        if (passed, len(cases)) != (previous["passed"], previous["total"]):
            raise ValueError(f"{entry}: recorded score mismatch")
        print(f"{entry}: {passed}/{len(cases)} replayed")
    return 0

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--seed", type=int, default=59111)
    parser.add_argument("--replay", action="store_true")
    args = parser.parse_args()
    if args.replay:
        return replay(args.output)
    args.output.mkdir()
    random_source = random.Random(args.seed)
    results = {}
    for entry, (task, oracle, inputs) in TASKS.items():
        cases = [[], *(inputs(random_source) for _ in range(8))]
        started = time.monotonic()
        result = {"status": "generation_error"}
        try:
            source = generate(task, model=MODEL)
        except (OSError, ValueError, SyntaxError, RecursionError) as error:
            result["error_class"] = type(error).__name__
        else:
            (args.output / f"{entry}.py").write_text(source, encoding="utf-8")
            result["source_sha256"] = hashlib.sha256(source.encode()).hexdigest()
            if validate_entry(source, entry):
                verdicts = [
                    check(source, entry, Case(f"case {index}", values, oracle(values)))
                    for index, values in enumerate(cases)
                ]
                result.update(status="pass" if all(row is None for row in verdicts) else "fail",
                              passed=sum(row is None for row in verdicts),
                              total=len(cases), failures=[row for row in verdicts if row])
            else:
                result.update(status="invalid_entry", passed=0, total=len(cases))
        result["elapsed_seconds"] = round(time.monotonic() - started, 3)
        results[entry] = result
        print(entry, result["status"], flush=True)
        temporary = args.output / "report.tmp"
        temporary.write_text(json.dumps(dict(seed=args.seed, model=MODEL, results=results),
                                        indent=2) + "\n", encoding="utf-8")
        temporary.replace(args.output / "report.json")


if __name__ == "__main__":
    raise SystemExit(main())
