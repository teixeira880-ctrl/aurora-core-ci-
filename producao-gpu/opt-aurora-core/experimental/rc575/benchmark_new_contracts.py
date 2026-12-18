import json

from evaluate_drafts import ROOT
from rc575_generate import generate
from rc575_sandbox import run_guest

CASES = {
    "unique_in_order": (
        "Implement unique_in_order(values), taking a single-pass iterable of hashable "
        "values and returning a list of first occurrences in order.",
        "assert unique_in_order(x for x in [4, 1, 4, 2, 1]) == [4, 1, 2]\n"
        "assert unique_in_order(iter([])) == []",
    ),
    "group_ranges": (
        "Implement group_ranges(values). Given a sorted single-pass iterable of distinct "
        "integers, return a list of inclusive (start, end) tuples of consecutive runs.",
        "assert group_ranges(iter([-4, -3, 0, 3, 4, 5])) == [(-4, -3), (0, 0), (3, 5)]\n"
        "assert group_ranges(iter([])) == []",
    ),
}


def main():
    report = {}
    folder = ROOT / "drafts-new-contracts"
    folder.mkdir(exist_ok=True)
    for name, (task, gate) in CASES.items():
        source = generate(task, model="qwen3:4b-instruct-2507-q4_K_M")
        result = run_guest(source + "\n" + gate + "\nprint('checks completed')\n")
        result["passed"] = result["exit_code"] == 0 and result["stdout"] == "checks completed\n"
        with (folder / f"{name}.py").open("x", encoding="utf-8") as file:
            file.write(source)
        report[name] = result
        print(name, result["passed"], flush=True)
        (ROOT / "rc575b_new_contracts.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    main()
