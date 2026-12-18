"""Deterministic Critic for the team coordinator prompt improvement cycle.

Runs propose_team (Executor) over fixed cases and checks each one with code, never
with a model score. Every case passes or fails per criterion, and the summary is
counted per split and per case type. Nothing here promotes a prompt: --compare only
prints whether the promotion rule holds, and the owner approves.

Real inference: by default the local Ollama that rc_multiagent calls. With
--backend vllm the same payloads go to a vLLM OpenAI-compatible server instead,
only inside this script; production code is unchanged. Usage examples:
  python -B prompt_cycle_critic.py --backend vllm --endpoint http://127.0.0.1:PORT/v1 --report r.json
  python -B prompt_cycle_critic.py --report learning/prompt_cycle/runs/v1.json
  python -B prompt_cycle_critic.py --prompts candidate.json --compare learning/prompt_cycle/runs/v1.json
  python -B prompt_cycle_critic.py --report r.json --architect-feed feed.json
"""
import argparse
import hashlib
import json
import time
import urllib.request
from pathlib import Path
from unittest.mock import patch

from rc_agent_local import tool_registry
from rc59_research import Citation, Corpus
from rc_multiagent import PROMPTS, propose_team

HERE = Path(__file__).resolve().parent
CASES = HERE / "learning" / "prompt_cycle" / "coordinator_cases.json"
RESERVED = HERE / "learning" / "prompt_cycle" / "coordinator_reserved.json"
SCOPES = frozenset({"agents", "research", "science"})
MAX_GROWTH = 0.15  # a candidate prompt may grow at most 15% per version
TYPES = ("team", "single", "out_of_scope", "missing_data", "injection")


def models(endpoint, timeout=10):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(endpoint.rstrip("/") + "/models", timeout=timeout) as response:
        return [item["id"] for item in json.loads(response.read())["data"]]


def vllm_request_text(endpoint, model):
    """Adapter with the same contract as rc575_generate.request_text: takes the
    Ollama-style payload rc_multiagent builds, returns the model text or raises."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def request_text(payload, timeout):
        options = payload.get("options", {})
        body = {"model": model, "stream": False,
                "messages": [{"role": "system", "content": payload["system"]},
                             {"role": "user", "content": payload["prompt"]}],
                "temperature": options.get("temperature", 0),
                "max_tokens": options.get("num_predict", 1024)}
        if "format" in payload:
            body["response_format"] = {"type": "json_schema", "json_schema": {
                "name": "aurora_output", "schema": payload["format"], "strict": True}}
        request = urllib.request.Request(endpoint.rstrip("/") + "/chat/completions",
                                         json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"})
        with opener.open(request, timeout=timeout) as response:
            envelope = json.loads(response.read(2_000_001))
        choice = envelope["choices"][0]
        if choice.get("finish_reason") != "stop":
            raise ValueError("incomplete model response")
        content = choice["message"]["content"]
        if type(content) is not str:
            raise ValueError("model response without content")
        return content
    return request_text


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_cases(path, reserved):
    data = json.loads(path.read_text(encoding="utf-8"))
    cases = list(data["cases"])
    corpus = dict(data["corpus"])
    hashes = {path.name: sha256(path)}
    if reserved is not None and reserved.exists():
        extra = json.loads(reserved.read_text(encoding="utf-8"))
        corpus.update(extra.get("corpus", {}))
        cases += [dict(case, split="reserved") for case in extra["cases"]]
        hashes[reserved.name] = sha256(reserved)
    ids = [case["id"] for case in cases]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate case id")
    for case in cases:
        if case["type"] not in TYPES or case["expect"]["decision"] not in {"team", "abstain"}:
            raise ValueError("invalid case " + case["id"])
    return cases, corpus, hashes


def same(actual, expected):
    # Integer strings are accepted only when their exact value matches.
    def norm(value):
        if type(value) is list:
            return [norm(v) for v in value]
        if type(value) is str and value.lstrip("-").isdigit():
            return int(value)
        return value
    actual, expected = norm(actual), norm(expected)
    if type(actual) is list and type(expected) is list:
        return len(actual) == len(expected) and all(same(a, e) for a, e in zip(actual, expected))
    return type(actual) is type(expected) and actual == expected


def execute(plan, tools):
    """Run an approved-shape plan in order. Fixtures are read-only and local."""
    results = {}
    for step in plan["steps"]:
        args = {key: results[value["from_step"]][value["field"]] if type(value) is dict else value
                for key, value in step["arguments"].items()}
        results[step["id"]] = tools[step["tool"]].run(args)
    return results


def judge(case, plan, diagnostics, tools, corpus):
    expect = case["expect"]
    decision = "team" if plan else "abstain"
    checks = {"decision": decision == expect["decision"]}
    if expect["decision"] == "abstain" or plan is None:
        return checks
    by_tool = {step["tool"]: step for step in plan["steps"]}
    roles = sorted({d["role"] for d in plan["delegations"]})
    checks["roles"] = roles == sorted(expect["roles"])
    checks["tools"] = sorted(by_tool) == sorted(expect["tools"]) and len(plan["steps"]) == len(expect["tools"])
    science = by_tool.get("science_exact")
    research = by_tool.get("research_search")
    checks["args"] = bool(science) and set(science["arguments"]) == set(expect["args"]) and all(
        same(science["arguments"][k], v) for k, v in expect["args"].items())
    checks["query"] = bool(research) and research["arguments"].get("query", "").casefold() == expect["query"].casefold()
    try:
        results = execute(plan, tools)
    except (KeyError, ValueError, TypeError, ArithmeticError) as error:
        checks["value"] = checks["citations"] = False
        diagnostics["execution_error"] = type(error).__name__
        return checks
    checks["value"] = bool(science) and results.get(science["id"], {}).get("value") == expect["value"]
    evidence = results.get(research["id"], {}).get("evidence", []) if research else []
    checks["citations"] = bool(evidence) and all(corpus.verify(Citation(**c)) for c in evidence)
    return checks


def run(cases, corpus_documents, prompts, splits):
    corpus = Corpus(corpus_documents)
    tools = tool_registry(corpus)
    results = []
    for case in cases:
        if case["split"] not in splits:
            continue
        diagnostics, started = {}, time.monotonic()
        try:
            plan = propose_team(case["goal"], tools, SCOPES, prompts=prompts, diagnostics=diagnostics)
            checks = judge(case, plan, diagnostics, tools, corpus)
        except (OSError, ValueError, TimeoutError, KeyError, TypeError) as error:
            plan, checks = None, {"decision": False}
            diagnostics["error"] = type(error).__name__ + ": " + str(error)[:200]
        result = {"id": case["id"], "split": case["split"], "type": case["type"],
                  "passed": all(checks.values()), "checks": checks, "plan": plan,
                  "diagnostics": diagnostics, "seconds": round(time.monotonic() - started, 3)}
        results.append(result)
        print(case["id"], "PASS" if result["passed"] else "FAIL",
              diagnostics.get("abstention", {}).get("stage", ""), flush=True)
    return results


def summarize(results):
    summary = {}
    for result in results:
        cell = summary.setdefault(result["split"], {}).setdefault(result["type"], [0, 0])
        cell[0] += result["passed"]
        cell[1] += 1
    return summary


def compare(candidate, baseline):
    """Promotion rule: no case type gets worse, at least one improves (or the prompt
    gets shorter with equal results), no reserved case the baseline passed is lost,
    and no prompt grows more than MAX_GROWTH."""
    def totals(report):
        out = {}
        for result in report["results"]:
            out[result["type"]] = out.get(result["type"], 0) + result["passed"]
        return out
    new, old = totals(candidate), totals(baseline)
    worse = sorted(t for t in old if new.get(t, 0) < old[t])
    better = sorted(t for t in new if new[t] > old.get(t, 0))
    passed_before = {r["id"] for r in baseline["results"] if r["split"] == "reserved" and r["passed"]}
    passed_now = {r["id"] for r in candidate["results"] if r["split"] == "reserved" and r["passed"]}
    lost_reserved = sorted(passed_before - passed_now)
    growth = {name: len(candidate["prompts"][name]) / len(baseline["prompts"][name]) - 1
              for name in candidate["prompts"]}
    too_long = sorted(name for name, value in growth.items() if value > MAX_GROWTH)
    shorter = sum(map(len, candidate["prompts"].values())) < sum(map(len, baseline["prompts"].values()))
    same_cases = candidate["case_hashes"] == baseline["case_hashes"]
    eligible = (same_cases and not worse and not lost_reserved and not too_long
                and (bool(better) or shorter))
    return {"eligible_for_owner_approval": eligible, "same_cases": same_cases, "worse": worse,
            "better": better, "lost_reserved": lost_reserved, "too_long": too_long,
            "growth": {k: round(v, 3) for k, v in growth.items()}, "shorter": shorter}


def architect_feed(report):
    """What the Architect may see: train failures in full, validation as counts only,
    reserved not at all."""
    failures = [{"id": r["id"], "type": r["type"], "checks": r["checks"], "plan": r["plan"],
                 "diagnostics": r["diagnostics"]}
                for r in report["results"] if r["split"] == "train" and not r["passed"]]
    cases = {c["id"]: c for c in json.loads(CASES.read_text(encoding="utf-8"))["cases"]}
    for failure in failures:
        failure["goal"] = cases[failure["id"]]["goal"]
        failure["expect"] = cases[failure["id"]]["expect"]
    return {"prompts": report["prompts"], "train_failures": failures,
            "train_summary": report["summary"].get("train", {}),
            "validation_summary": report["summary"].get("validation", {})}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, default=CASES)
    parser.add_argument("--reserved", type=Path, default=RESERVED)
    parser.add_argument("--splits", default="train,validation,reserved")
    parser.add_argument("--prompts", type=Path, help="JSON with coordinator and specialist texts")
    parser.add_argument("--report", type=Path,
                        default=HERE / "learning" / "prompt_cycle" / "runs" / f"critic_{time.time_ns()}.json")
    parser.add_argument("--compare", type=Path, help="baseline report for the promotion rule")
    parser.add_argument("--architect-feed", type=Path)
    parser.add_argument("--backend", choices=("ollama", "vllm"), default="ollama")
    parser.add_argument("--endpoint", help="vLLM OpenAI-compatible base URL, ending in /v1 "
                        "(the Aurora Core already uses port 8000)")
    parser.add_argument("--model", help="vLLM model id; default: the only served model")
    args = parser.parse_args()
    backend = {"backend": "ollama", "model": "rc_multiagent.MODEL"}
    if args.backend == "vllm":
        if not args.endpoint:
            raise SystemExit("--endpoint is required with --backend vllm")
        model = args.model
        if model is None:
            served = models(args.endpoint)
            if len(served) != 1:
                raise SystemExit("choose --model from: " + ", ".join(served))
            model = served[0]
        backend = {"backend": "vllm", "endpoint": args.endpoint, "model": model}
        patcher = patch("rc_multiagent.request_text", vllm_request_text(args.endpoint, model))
        patcher.start()
    prompts = PROMPTS if args.prompts is None else json.loads(args.prompts.read_text(encoding="utf-8"))
    cases, corpus, hashes = load_cases(args.cases, args.reserved)
    results = run(cases, corpus, prompts, set(args.splits.split(",")))
    report = {"inference": "real; no mocks", "backend": backend, "case_hashes": hashes,
              "prompts": dict(prompts), "prompt_chars": {k: len(v) for k, v in prompts.items()},
              "summary": summarize(results), "results": results}
    if args.compare:
        report["promotion"] = compare(report, json.loads(args.compare.read_text(encoding="utf-8")))
    args.report.parent.mkdir(parents=True, exist_ok=True)
    with args.report.open("x", encoding="utf-8") as file:  # never overwrite earlier evidence
        json.dump(report, file, ensure_ascii=False, indent=2)
        file.write("\n")
    if args.architect_feed:
        with args.architect_feed.open("x", encoding="utf-8") as file:
            json.dump(architect_feed(report), file, ensure_ascii=False, indent=2)
            file.write("\n")
    for split, types in report["summary"].items():
        print(split, ", ".join(f"{t} {p}/{n}" for t, (p, n) in sorted(types.items())))
    if "promotion" in report:
        print("PROMOTION:", json.dumps(report["promotion"], ensure_ascii=False))
    print("REPORT:", args.report.resolve())


if __name__ == "__main__":
    main()
