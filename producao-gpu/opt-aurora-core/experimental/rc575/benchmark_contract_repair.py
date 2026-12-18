import argparse
import json
import tempfile
from pathlib import Path

from benchmark_drafts import TASKS
from benchmark_new_contracts import CASES as ADDITIONAL_TASKS
from evaluate_drafts import ROOT
from rc575_contracts import Case, check, repair
from rc575_symbolic import InputRepresentation

REPRESENTATIONS = {
    "merge_intervals": InputRepresentation.FINITE_PAIR_SEQUENCE,
    "running_totals": InputRepresentation.FINITE_SEQUENCE,
    "group_ranges": InputRepresentation.FINITE_SEQUENCE,
}
MODELS = ("qwen3:4b-instruct-2507-q4_K_M", "qwen2.5:7b")
PUBLIC = {
    "merge_intervals": (
        Case("empty iterator has no intervals; test after consuming or peeking, since an iterator can be truthy", [], []),
        Case("list-pair inputs produce tuple-pair outputs", [[3, 5]], [(3, 5)]),
    ),
    "running_totals": (Case("single-pass iteration without indexing", [1, -3], [1, -2]),),
    "top_frequencies": (
        Case("resolve ties globally before limiting results", ["z", "z", "a", "a"], [("a", 2)], (1,)),
    ),
    "unique_in_order": (
        Case("track previously seen values even across intervening elements", [1, 2, 1], [1, 2]),
    ),
    "group_ranges": (
        Case("empty one-shot iterator yields no ranges", [], []),
        Case("one-shot input, including a final singleton range", [1, 2, 4], [(1, 2), (4, 4)]),
    ),
}
ACCEPTANCE = {
    "merge_intervals": (
        Case("empty one-shot sequence", [], []),
        Case("sorted, merged, typed, unchanged input", [[20, 25], [-3, 0], [0, 7]], [(-3, 7), (20, 25)], one_pass=False),
    ),
    "running_totals": (
        Case("cancellation and negative sums", [8, -8, -1, 7], [8, 0, -1, 6]),
        Case("empty single-pass sequence", [], []),
    ),
    "top_frequencies": (
        Case("ties at the cutoff", ["k", "d", "c", "k", "d", "c"], [("c", 2), ("d", 2)], (2,)),
        Case("negative limit", ["z"], [], (-5,)),
    ),
    "unique_in_order": (
        Case("mixed duplicates and equality", ["d", "", "d", "l", "", "m"], ["d", "", "l", "m"]),
        Case("empty input", [], []),
    ),
    "group_ranges": (
        Case("runs crossing zero and singleton gaps", [-2, -1, 0, 6, 9, 10], [(-2, 0), (6, 6), (9, 10)]),
        Case("one item", [17], [(17, 17)]),
        Case("empty input", [], []),
    ),
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    parser.add_argument("--case", action="append", choices=PUBLIC)
    parser.add_argument("--symbolic", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    with args.report.open("x", encoding="utf-8") as file:
        file.write("{}\n")
    report = {}
    for name in args.case or PUBLIC:
        task = TASKS[name] if name in TASKS else ADDITIONAL_TASKS[name][0]
        folder = "drafts-reviewed" if name in TASKS else "drafts-new-contracts"
        initial = (ROOT / folder / f"{name}.py").read_text(encoding="utf-8")
        representation = REPRESENTATIONS.get(name) if args.symbolic else None
        candidate, attempts = repair(
            task, name, initial, PUBLIC[name], () if args.offline else MODELS,
            representation=representation,
            global_uniqueness=args.symbolic and name == "unique_in_order",
        )
        failures = None if candidate is None else [
            failure for case in ACCEPTANCE[name]
            if (failure := check(candidate, name, case)) is not None
        ]
        report[name] = dict(attempts=attempts, acceptance_failures=failures, passed=failures == [])
        with tempfile.NamedTemporaryFile("w", dir=args.report.parent, encoding="utf-8",
                                         delete=False) as file:
            staging = Path(file.name)
            json.dump(report, file, indent=2)
            file.write("\n")
        staging.replace(args.report)
        print(name, report[name]["passed"], flush=True)


if __name__ == "__main__":
    main()
