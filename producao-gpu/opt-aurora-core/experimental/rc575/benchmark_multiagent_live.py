"""Real Ollama benchmark in a disposable identity-scoped workspace. No paid APIs."""
import argparse
import http.client
import json
import secrets
import tempfile
import threading
import time
from pathlib import Path

from rc_identity import IdentityStore
from rc59_research import Citation, Corpus
from rc_studio import WorkspaceStudioServer

CASES = [
    {"id": "research_integral_pt", "goal": "Pesquisa no corpus local os termos memória transacional. Calcula também o integral exato entre 0 e 2 da interpolação dos pontos [0,1,2] com valores [0,1,4].",
     "query": "memória transacional", "args": {"operation": "integral", "nodes": [0,1,2], "values": [0,1,4], "bounds": [0,2]}, "value": "8/3"},
    {"id": "research_derivative_en", "goal": "Search the local corpus for thermal fixture. Also compute the first derivative at 1 of the exact interpolant with nodes [0,1,2] and values [1,3,7].",
     "query": "thermal fixture", "args": {"operation": "derivative", "nodes": [0,1,2], "values": [1,3,7], "point": 1, "order": 1}, "value": "3"},
    {"id": "single_specialist", "goal": "Calculate the exact integral from 0 to 1 of the interpolant with nodes [0,1], values [0,2]. No research or skill lookup needed.", "abstain": True},
    {"id": "unsupported", "goal": "Publish my website and install a new desktop service. No scientific calculation, research or skill lookup is requested.", "abstain": True},
]


def call(port, token, method, path, body=None):
    headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json"}
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=250)
    try:
        conn.request(method, path, body=None if body is None else json.dumps(body), headers=headers)
        response = conn.getresponse()
        return response.status, json.loads(response.read())
    finally:
        conn.close()


def expected_args(actual, expected):
    # Compare independently supplied fixture parameters after execution. Integer
    # strings are accepted only if their exact values agree with the fixture.
    if set(actual) != set(expected):
        return False
    def normalize(value):
        if type(value) is list:
            return [normalize(v) for v in value]
        if type(value) is str and value.lstrip("-").isdigit():
            return int(value)
        return value
    def same(a, b):
        a, b = normalize(a), normalize(b)
        if type(a) is not type(b):
            return False
        if type(a) is list:
            return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
        return a == b
    return all(same(actual[k], v) for k, v in expected.items())


def evaluate(port, token, case, corpus):
    result = {"id": case["id"], "passed": False}
    started = time.monotonic()
    try:
        status, response = call(port, token, "POST", "/v1/agent/team-proposals", {"goal": case["goal"]})
        result.update(proposal_http=status, proposal=response)
        if status != 200:
            return result
        plan = response.get("plan")
        if case.get("abstain"):
            result["passed"] = plan is None and response.get("status") == "abstained"
            return result
        if plan is None:
            return result
        status, saved = call(port, token, "POST", "/v1/agent/plans", {"plan": plan})
        result["save_http"] = status
        if status != 200:
            return result
        # All calls affect only temporary read-only research/science fixtures.
        for _ in plan["steps"]:
            status, trace = call(port, token, "POST", "/v1/agent/advance", {"id": saved["id"]})
            result.update(execution_http=status, trace=trace)
            if status != 200:
                return result
            if trace["events"][-1]["kind"] in {"completed", "stopped"}:
                break
        events = {e["step"]: e["detail"] for e in trace["events"] if e["kind"] == "result"}
        by_tool = {step["tool"]: step for step in plan["steps"]}
        if len(plan["steps"]) != 2 or set(by_tool) != {"science_exact", "research_search"}:
            return result
        science, research = by_tool["science_exact"], by_tool["research_search"]
        citations = events.get(research["id"], {}).get("evidence", [])
        result["passed"] = bool(
            trace["events"][-1]["kind"] == "completed"
            and {d["role"] for d in plan["delegations"]} == {"scientist", "researcher"}
            and expected_args(science["arguments"], case["args"])
            and research["arguments"].get("query", "").casefold() == case["query"].casefold()
            and events.get(science["id"], {}).get("value") == case["value"]
            and citations and all(corpus.verify(Citation(**c)) for c in citations))
    except (OSError, ValueError, KeyError, TypeError, http.client.HTTPException) as error:
        result["error"] = type(error).__name__
    finally:
        result["seconds"] = round(time.monotonic() - started, 3)
    return result


def benchmark():
    corpus = Corpus({"pt.txt": "A memória transacional guarda registos verificáveis.",
                     "en.txt": "A thermal fixture with verifiable evidence."})
    with tempfile.TemporaryDirectory() as working:
        root = Path(working)
        registry = IdentityStore(root / "identities.sqlite")
        token = secrets.token_urlsafe(32)
        registry.add("operator", {"agents", "research", "science"}, token)
        with WorkspaceStudioServer(0, registry, root / "workspaces", corpus) as server:
            worker = threading.Thread(target=server.serve_forever)
            worker.start()
            try:
                results = []
                for case in CASES:
                    result = evaluate(server.server_port, token, case, corpus)
                    results.append(result)
                    print(result["id"], "PASS" if result["passed"] else "FAIL", flush=True)
            finally:
                server.shutdown()
                worker.join()
    return {"passed": sum(r["passed"] for r in results), "total": len(CASES),
            "inference": "Ollama local, real HTTP; no mocks", "results": results,
            "production_ready": False, "autonomous_learning_verified": False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--report", type=Path, default=Path("learning/evaluations") / f"multiagent_live_{time.time_ns()}.json")
    args = parser.parse_args()
    args.report.parent.mkdir(parents=True, exist_ok=True)
    report = benchmark()
    with args.report.open("x", encoding="utf-8") as file:
        json.dump(report, file, ensure_ascii=False, indent=2)
        file.write("\n")
    print(f"LIVE: {report['passed']}/{report['total']}")
    print("REPORT:", args.report.resolve())
    return int(report["passed"] != report["total"])


if __name__ == "__main__":
    raise SystemExit(main())
