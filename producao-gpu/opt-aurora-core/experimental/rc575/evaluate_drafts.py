import json
from pathlib import Path

from rc575_sandbox import run_guest

ROOT = Path(__file__).resolve().parent / "learning" / "evaluations"
CASES = {
    "merge_intervals": [
        "merge_intervals(iter([])) == []",
        "merge_intervals(iter([(7, 9), (3, 5), (1, 3)])) == [(1, 5), (7, 9)]",
        "merge_intervals([[3, 4], [1, 2]]) == [(1, 2), (3, 4)]",
    ],
    "running_totals": [
        "running_totals(iter([])) == []",
        "running_totals(iter([2, -3, 4])) == [2, -1, 3]",
        "running_totals([4, 0]) == [4, 4]",
    ],
    "top_frequencies": [
        "top_frequencies(iter(['z', 'a', 'z', 'a', 'c']), 2) == [('a', 2), ('z', 2)]",
        "top_frequencies(iter(['a']), 0) == []",
        "top_frequencies(iter(['b', 'b', 'a']), 1) == [('b', 2)]",
    ],
}


def evaluate(source, name):
    return [
        run_guest(source + "\nassert (" + check + "), 'contract assertion failed'\n")
        for check in CASES[name]
    ]


def main():
    report = {}
    for folder in ("drafts", "drafts-reviewed"):
        group = report[folder] = {}
        for name in CASES:
            source = (ROOT / folder / f"{name}.py").read_text(encoding="utf-8")
            results = evaluate(source, name)
            group[name] = results
            print(folder, name, [r["exit_code"] for r in results], flush=True)
    (ROOT / "rc575_functional.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
