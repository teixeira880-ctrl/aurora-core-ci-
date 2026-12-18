"""Diagnostic probe: why does the researcher specialist return an empty plan?

Runs only the researcher specialist call on the team cases, with a few prompt
variants, and records the raw model output. One variant drops the JSON schema and
asks the model to explain its decision in plain text. Read-only; no tools run.

  python3 -B prompt_cycle_probe.py --backend vllm --endpoint http://127.0.0.1:8799/v1 --model aurora-4b --report /tmp/probe.json
"""
import argparse
import json
import time
from pathlib import Path

import prompt_cycle_critic as critic
from rc_agent import DELEGATE_TOOLS
from rc_agent_planner import DESCRIPTIONS, MODEL, plan_schema
from rc575_generate import request_text as ollama_text
from rc_multiagent import SPECIALIST_PROMPT

CATALOG = {key: DESCRIPTIONS[key] for key in DELEGATE_TOOLS["researcher"]}
EXPLAIN = ("Before answering, say in one or two sentences whether you would return a step or an "
           "empty steps list for this assignment, and why. Then give the JSON you would return.")


def variants(case, assignment):
    goal = case["goal"]
    both = json.dumps({"original_goal": goal, "assignment": assignment}, ensure_ascii=False)
    only = json.dumps({"assignment": assignment}, ensure_ascii=False)
    system = SPECIALIST_PROMPT + json.dumps(CATALOG)
    return {
        "current": (system, both, True),
        "assignment_only": (system, only, True),
        "plain_system": ("Propose a research_search step for the assignment. Catalog: " + json.dumps(CATALOG), only, True),
        "explain_no_schema": (system + " " + EXPLAIN, both, False),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--backend", choices=("ollama", "vllm"), default="ollama")
    parser.add_argument("--endpoint")
    parser.add_argument("--model")
    parser.add_argument("--baseline", type=Path, default=critic.HERE / "learning/prompt_cycle/runs/baseline_v1.json")
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    send = ollama_text
    if args.backend == "vllm":
        send = critic.vllm_request_text(args.endpoint, args.model)
    cases = {c["id"]: c for c in critic.load_cases(critic.CASES, critic.RESERVED)[0]}
    baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
    schema = plan_schema(CATALOG)
    out = []
    for result in baseline["results"]:
        case = cases[result["id"]]
        researcher = [a for a in result["diagnostics"].get("assignments", []) if a["role"] == "researcher"]
        if case["split"] != "train" or case["type"] != "team" or not researcher:
            continue
        for name, (system, prompt, with_schema) in variants(case, researcher[0]["goal"]).items():
            payload = {"model": MODEL, "stream": False, "system": system, "prompt": prompt,
                       "options": {"temperature": 0, "num_predict": 512, "num_ctx": 4096}}
            if with_schema:
                payload["format"] = schema
            started = time.monotonic()
            try:
                text = send(payload, 60)
            except Exception as error:  # record every failure, this is a probe
                text = "ERROR " + type(error).__name__ + ": " + str(error)[:300]
            out.append({"id": case["id"], "variant": name, "output": text[:1500],
                        "seconds": round(time.monotonic() - started, 3)})
            print(case["id"], name, text[:120].replace("\n", " "), flush=True)
    with args.report.open("x", encoding="utf-8") as file:
        json.dump({"backend": args.backend, "model": args.model, "results": out}, file, ensure_ascii=False, indent=1)
    print("REPORT:", args.report)


if __name__ == "__main__":
    main()
