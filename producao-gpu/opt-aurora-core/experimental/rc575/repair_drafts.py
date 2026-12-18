import ast
import json
from pathlib import Path

from benchmark_drafts import TASKS
from evaluate_drafts import ROOT
from rc575_generate import generate
from rc575_sandbox import run_guest

# Public contract probes provide failure categories. Separate checks gate acceptance.
PROBES = {
    "merge_intervals": ("merge_intervals(iter([])) == []", "empty one-shot iterator"),
    "running_totals": ("running_totals(iter([2, -3])) == [2, -1]", "one-shot iterator"),
    "top_frequencies": (
        "top_frequencies(['z', 'a', 'z', 'a'], 2)[0][0] == 'a'",
        "lexicographic tie-break for equal counts",
    ),
}
GATES = {
    "merge_intervals": """
items = [[10, 11], [2, 5], [4, 8]]
assert merge_intervals(iter(items)) == [(2, 8), (10, 11)]
assert items == [[10, 11], [2, 5], [4, 8]]
assert merge_intervals(iter([])) == []
""",
    "running_totals": """
assert running_totals(x for x in [-5, 6, 8]) == [-5, 1, 9]
assert running_totals(iter([])) == []
""",
    "top_frequencies": """
assert top_frequencies(iter(['x', 'w', 'x', 'w', 'z']), 1) == [('w', 2)]
assert top_frequencies(iter(['z']), -1) == []
""",
}


def main():
    report = {}
    folder = ROOT / "drafts-repaired"
    folder.mkdir(exist_ok=True)
    for name, task in TASKS.items():
        original = (ROOT / "drafts-reviewed" / f"{name}.py").read_text(encoding="utf-8")
        check, category = PROBES[name]
        probe = run_guest(original + "\nassert (" + check + ")\n")
        row = report[name] = {"initial_probe": probe, "feedback": None}
        candidate = original
        if probe["exit_code"] != 0:
            row["feedback"] = category
            candidate = generate(
                f"{task}\nA sandbox test failed in this category: {category}. "
                f"Repair all contract violations. Prior draft:\n{original}"
            )
        functions = [node.name for node in ast.parse(candidate).body
                     if isinstance(node, ast.FunctionDef)]
        row["function_present"] = name in functions
        row["held_out"] = run_guest(candidate + "\n" + GATES[name])
        row["passed"] = row["function_present"] and row["held_out"]["exit_code"] == 0
        with (folder / f"{name}.py").open("x", encoding="utf-8") as file:
            file.write(candidate)
        print(name, row["passed"], flush=True)
        (ROOT / "rc575b_repair.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    main()
