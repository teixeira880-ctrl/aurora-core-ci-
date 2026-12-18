import argparse
import json
import secrets
import tempfile
from pathlib import Path

from benchmark_lending import request
from benchmark_workspace_backup import serve
from rc_identity import IdentityStore


def benchmark():
    token, peer = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    result = {}
    with tempfile.TemporaryDirectory() as working:
        folder = Path(working)
        registry = IdentityStore(folder / "identities.sqlite")
        registry.add("author", ["code"], token)
        registry.add("second", ["code"], peer)
        with serve(registry, folder / "workspaces") as (_, port):
            status, received = request(port, "POST", "/v1/code/drafts", token, {
                "task": "Write cumulative_totals, returning a list of running integer sums for a single-pass iterable. Empty input returns an empty list.",
                "entry": "cumulative_totals",
                "cases": [
                    {"label": "empty", "input": [], "expected": [], "one_pass": True},
                    {"label": "balances", "input": [17, -19, 50, -9], "expected": [17, -2, 48, 39], "one_pass": True},
                    {"label": "repeated zero", "input": [0, 0, 3], "expected": [0, 0, 3], "one_pass": True},
                ],
            }, timeout=90)
            result["live_wasi_contract"] = dict(
                http=status, draft=received, passed=status == 200 and received["evidence"]["passed"] == 3,
            )
            if status == 200:
                path = "/v1/code/drafts/" + received["id"]
                code, found = request(port, "GET", path, token)
                result["owner_retrieval"] = dict(http=code, passed=code == 200 and found == received)
                code, _ = request(port, "GET", path, peer)
                result["peer_denial"] = dict(http=code, passed=code == 404)
    return dict(passed=sum(row["passed"] for row in result.values()), total=3, checks=result)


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
