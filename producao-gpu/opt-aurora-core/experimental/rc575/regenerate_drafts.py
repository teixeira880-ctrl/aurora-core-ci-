import argparse
import json

from benchmark_drafts import TASKS
from evaluate_drafts import ROOT
from rc575_generate import MODEL, generate
from rc575_sandbox import run_guest
from repair_drafts import GATES

DIAGNOSTICS = {
    "merge_intervals": "Handle an empty iterator, and return tuples even when the input intervals are lists.",
    "running_totals": "Process values in a single traversal. A one-shot iterator does not support indexing, slicing or len.",
    "top_frequencies": "Use both required sort criteria explicitly. Counter.most_common breaks ties by first encounter.",
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--fallback", action="store_true")
    args = parser.parse_args()
    model = "qwen3:4b-instruct-2507-q4_K_M" if args.fallback else MODEL
    label = "fallback" if args.fallback else "regeneration"
    folder = ROOT / f"drafts-{label}"
    folder.mkdir(exist_ok=True)
    report = {}
    for name, task in TASKS.items():
        candidate = generate(f"{task}\n{DIAGNOSTICS[name]}\nStart with a fresh implementation.", model=model)
        result = run_guest(candidate + "\n" + GATES[name] + "\nprint('checks completed')\n")
        result["passed"] = result["exit_code"] == 0 and result["stdout"] == "checks completed\n"
        with (folder / f"{name}.py").open("x", encoding="utf-8") as file:
            file.write(candidate)
        report[name] = result
        print(name, result["passed"], flush=True)
        (ROOT / f"rc575b_{label}.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )


if __name__ == "__main__":
    main()
