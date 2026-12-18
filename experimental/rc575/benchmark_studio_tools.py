import argparse
import json
import secrets
import tempfile
import time
from pathlib import Path

from benchmark_lending import request
from benchmark_workspace_backup import serve
from rc_identity import IdentityStore


def benchmark():
    started = time.monotonic()
    evidence = {}
    with tempfile.TemporaryDirectory() as working:
        folder = Path(working)
        registry = IdentityStore(folder / "identities.sqlite")
        token, peer = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        registry.add("operator", {"chat", "agents", "science"}, token)
        registry.add("second", {"chat", "agents"}, peer)
        with serve(registry, folder / "workspaces") as (_, port):
            status, reply = request(port, "POST", "/v1/chat", token, {
                "message": "What is seven plus five? Return the number only.", "revision": 0,
            })
            evidence["live_chat"] = dict(http=status, response=reply, passed=status == 200 and (
                reply["turn"]["assistant"].strip(" .") == "12"
            ))
            status, history = request(port, "GET", "/v1/chat", peer)
            evidence["isolated_history"] = dict(http=status, passed=status == 200 and history["revision"] == 0)
            status, proposal = request(port, "POST", "/v1/agent/proposals", token, {
                "goal": "Find the exact integral from 0 to 2 with nodes [0, 1, 2] and values [0, 1, 4].",
            })
            evidence["live_plan"] = dict(http=status, proposal=proposal, passed=False)
            if status == 200 and proposal.get("plan"):
                saved_status, saved = request(port, "POST", "/v1/agent/plans", token,
                                              {"plan": proposal["plan"]})
                if saved_status == 200:
                    identifier = saved["id"]
                    advanced_status, trace = request(port, "POST", "/v1/agent/advance", token,
                                                      {"id": identifier})
                    private_status, _ = request(port, "GET", f"/v1/agent/plans/{identifier}", peer)
                    trace_items = trace.get("events", [])
                    evidence["live_plan"].update(
                        execution_http=advanced_status, trace=trace_items,
                        passed=advanced_status == 200 and trace_items[-1]["kind"] == "completed"
                        and trace_items[-2]["detail"].get("value") == "8/3",
                    )
                    evidence["private_plan"] = dict(http=private_status, passed=private_status == 404)
    return dict(passed=sum(row["passed"] for row in evidence.values()), total=4,
                seconds=round(time.monotonic() - started, 3), checks=evidence)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    evidence = benchmark()
    with args.report.open("x", encoding="utf-8") as file:
        json.dump(evidence, file, indent=2)
        file.write("\n")
    print(f"{evidence['passed']}/{evidence['total']}")
    return int(evidence["passed"] != evidence["total"])


if __name__ == "__main__":
    raise SystemExit(main())
