"""Seeded application workflow cross-check against an independent ledger."""
import argparse
import json
import random
import secrets
import tempfile
from pathlib import Path

from benchmark_lending import request, serve
from rc_lending_lab import open_store

CAPACITIES = {"camera": 1, "tripod": 2}


def expected(ledger, action):
    identifier = action["id"]
    if action["op"] == "return":
        if identifier not in ledger:
            return 404, ledger
        return 200, {key: loan for key, loan in ledger.items() if key != identifier}
    sku = action["sku"]
    if sku not in CAPACITIES:
        return 404, ledger
    occupied = [loan["sku"] for loan in ledger.values()].count(sku)
    if identifier in ledger or occupied >= CAPACITIES[sku]:
        return 409, ledger
    return 201, dict(ledger, **{identifier: {"sku": sku, "borrower": action["borrower"]}})


def benchmark(folder, seed):
    generator = random.Random(seed)
    token = secrets.token_urlsafe(32)
    ledger = {}
    revision = 0
    trace = []
    with tempfile.TemporaryDirectory() as working:
        database = Path(working) / "inventory.sqlite"
        with serve(open_store(folder, database), token) as port:
            for _ in range(48):
                identifier = generator.choice(("r1", "r2", "r3", "r4", "r5"))
                if generator.random() < 0.60:
                    action = dict(op="checkout", id=identifier, borrower=generator.choice(("ana", "rui")),
                                  sku=generator.choice(("camera", "tripod", "lamp")))
                else:
                    action = dict(op="return", id=identifier)
                target_status, target_ledger = expected(ledger, action)
                target_revision = revision + int(target_status < 300)
                status, result = request(port, "POST", "/v1/actions", token,
                                         {"action": action, "revision": revision})
                snapshot_status, snapshot = request(port, "GET", "/v1/state", token)
                passed = (status == target_status and result.get("revision") == target_revision
                          and snapshot_status == 200 and snapshot.get("revision") == target_revision
                          and snapshot.get("state") == {"items": CAPACITIES, "loans": target_ledger})
                trace.append(dict(action=action, expected_status=target_status, status=status,
                                  revision=result.get("revision"), passed=passed))
                if not passed:
                    break
                ledger, revision = target_ledger, target_revision
    return dict(seed=seed, planned=48, executed=len(trace), passed=sum(row["passed"] for row in trace),
                final_revision=revision, trace=trace)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("project", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--seed", type=int, default=59156)
    args = parser.parse_args()
    report = benchmark(args.project, args.seed)
    with args.report.open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2)
        file.write("\n")
    print(f"{report['passed']}/{report['planned']} ({report['executed']} executed)")
    return int(report["passed"] != report["planned"])


if __name__ == "__main__":
    raise SystemExit(main())
