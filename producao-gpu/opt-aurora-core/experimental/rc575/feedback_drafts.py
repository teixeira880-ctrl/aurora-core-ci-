import json

from benchmark_drafts import TASKS
from evaluate_drafts import ROOT
from rc575_generate import generate
from rc575_sandbox import run_guest
from repair_drafts import GATES, PROBES


def main():
    report = json.loads((ROOT / "rc575b_fallback.json").read_text(encoding="utf-8"))
    folder = ROOT / "drafts-feedback"
    folder.mkdir(exist_ok=True)
    results = {}
    for name, previous in report.items():
        if previous["passed"]:
            continue
        source = (ROOT / "drafts-fallback" / f"{name}.py").read_text(encoding="utf-8")
        probe = run_guest(source + "\nassert (" + PROBES[name][0] + ")\n")
        errors = probe["stderr"].strip().splitlines()
        diagnostic = errors[-1] if errors else PROBES[name][1]
        task = f"{TASKS[name]}\nReview Python iterator semantics and trace the code before returning. "
        if diagnostic.startswith("IndexError:"):
            task += "An empty iterator can be truthy. Check the materialized list before indexing it. "
        task += f"Runtime diagnostic: {diagnostic}\nPrevious source:\n{source}"
        draft = generate(task, model="qwen3:4b-instruct-2507-q4_K_M")
        result = run_guest(draft + "\n" + GATES[name] + "\nprint('checks completed')\n")
        result["passed"] = result["exit_code"] == 0 and result["stdout"] == "checks completed\n"
        with (folder / f"{name}.py").open("x", encoding="utf-8") as file:
            file.write(draft)
        results[name] = result
        print(name, result["passed"], flush=True)
    (ROOT / "rc575b_feedback.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
