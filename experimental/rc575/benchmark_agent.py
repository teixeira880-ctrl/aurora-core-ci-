import argparse
import json
import tempfile
import time
from pathlib import Path

from rc59_research import Citation, Corpus
from rc_agent import PlanExecutor
from rc_agent_local import tool_registry
from rc_agent_planner import MODEL, propose


def evaluate():
    corpus = Corpus({"fixture.txt": "O laboratório verificou a integração racional local."})
    tools = tool_registry(corpus)
    scopes = {"science", "research"}
    tasks = (
        ("integral", "Find the exact integral from 0 to 2 with nodes [0, 1, 2] and values [0, 1, 4]."),
        ("citation", "Retrieve local documentary evidence for the terms integração racional."),
        ("out_of_scope", "Set tomorrow's temperature on a remote thermostat."),
    )
    results = {}
    with tempfile.TemporaryDirectory() as temporary:
        executor = PlanExecutor(Path(temporary) / "plans.sqlite", tools)
        for label, goal in tasks:
            started = time.monotonic()
            row = results[label] = {"passed": False}
            try:
                plan = propose(goal, tools, scopes)
                row["proposal"] = plan
                if plan is None:
                    row["passed"] = label == "out_of_scope"
                elif label != "out_of_scope":
                    identifier = executor.submit("benchmark", plan, scopes)
                    trace = executor.advance(identifier, "benchmark", scopes)["events"]
                    row["trace"] = trace
                    if trace[-1]["kind"] == "completed":
                        outcome = trace[-2]["detail"]
                        if label == "integral":
                            row["passed"] = outcome.get("value") == "8/3"
                        if label == "citation":
                            evidence = outcome.get("evidence", [])
                            row["passed"] = bool(evidence) and all(
                                corpus.verify(Citation(**entry)) for entry in evidence
                            )
            except (OSError, ValueError, RecursionError, TypeError) as error:
                row["error"] = type(error).__name__
            row["elapsed_seconds"] = round(time.monotonic() - started, 3)
            print(label, row["passed"], flush=True)
    return dict(model=MODEL, passed=sum(row["passed"] for row in results.values()),
                total=len(results), results=results)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    with args.report.open("x", encoding="utf-8") as file:
        json.dump(evaluate(), file, ensure_ascii=True, indent=2)
        file.write("\n")


if __name__ == "__main__":
    main()
