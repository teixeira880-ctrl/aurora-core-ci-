"""Independent client-side accuracy and latency smoke benchmark for the local API."""
import argparse
import http.client
import json
import math
import platform
import random
import secrets
import statistics
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from pathlib import Path

from rc575_contracts import Case
from rc576_memory import SkillStore
from rc58_api import LabServer


def request(port, method, route, token=None, body=None):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    headers = {"Content-Type": "application/json"}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    started = time.perf_counter_ns()
    try:
        connection.request(method, route, json.dumps(body) if body is not None else None, headers)
        response = connection.getresponse()
        return response.status, json.loads(response.read()), (time.perf_counter_ns() - started) / 1e6
    finally:
        connection.close()


def benchmark(seed):
    rng = random.Random(seed)
    rows = []
    with tempfile.TemporaryDirectory() as directory:
        store = SkillStore(Path(directory) / "benchmark.sqlite")
        identifier = store.admit(
            "def extrema(values): return [min(values), max(values)]",
            "extrema", [Case("finite list", [3, -1, 2], [-1, 3], one_pass=False)],
            provenance="independent API benchmark fixture", verifier="api-v1-fixture",
        )
        tokens = {name: secrets.token_urlsafe(32) for name in ("science", "memory")}
        with LabServer(0, tokens, store) as server:
            port = server.server_port
            worker = threading.Thread(target=server.serve_forever)
            worker.start()
            try:
                def accuracy_case(item):
                    offset, power, point, nodes = item
                    values = [(node - offset) ** power for node in nodes]
                    expected = power * (point - offset) ** (power - 1)
                    code, response, elapsed = request(port, "POST", "/v1/science/interpolant",
                        tokens["science"], dict(operation="derivative", nodes=nodes,
                            values=values, point=point, order=1))
                    return dict(group="exact_derivative", ms=elapsed, passed=(
                        code == 200 and response == {"status": "exact_interpolant",
                                                     "value": str(expected)}))

                fixtures = []
                for _ in range(32):
                    power = rng.randint(1, 4)
                    fixtures.append((rng.randint(-5, 5), power, rng.randint(-7, 7),
                                     rng.sample(range(-10, 11), power + 1)))
                with ThreadPoolExecutor(max_workers=4) as executor:
                    rows.extend(executor.map(accuracy_case, fixtures))
                nodes = [Fraction(index, 8) for index in range(9)]
                values = [Fraction(round(math.cos(float(x)) * 10**9), 10**9) for x in nodes]
                for index in range(1, 9):
                    high = Fraction(index, 9)
                    code, response, elapsed = request(port, "POST", "/v1/science/bounded",
                        tokens["science"], dict(operation="integral", nodes=list(map(str, nodes)),
                            values=list(map(str, values)), bounds=[0, str(high)], curvature=1,
                            sample_error="1/1000000000", tolerance="1/100"))
                    passed = code == 200 and response["status"] == "bounded_estimate"
                    if passed:
                        error = abs(float(Fraction(response["value"])) - math.sin(float(high)))
                        passed = error <= float(Fraction(response["absolute_error_bound"]))
                    rows.append(dict(group="bounded_integral", ms=elapsed, passed=passed))
                route = f"/v1/skills/{identifier}"
                for label, token, expected in (("skills_read", tokens["memory"], 200),
                                               ("wrong_scope", tokens["science"], 401)):
                    code, data, elapsed = request(port, "GET", route, token)
                    rows.append(dict(group=label, ms=elapsed, passed=(
                        code == expected and (code != 200 or data["identifier"] == identifier))))
                store.revoke(identifier, "benchmark lifecycle")
                code, _, elapsed = request(port, "GET", route, tokens["memory"])
                rows.append(dict(group="revoked_skill", ms=elapsed, passed=code == 404))
            finally:
                server.shutdown()
                worker.join()
    timings = sorted(row["ms"] for row in rows)
    return dict(seed=seed, python=platform.python_version(), system=platform.system(),
                passed=sum(row["passed"] for row in rows), total=len(rows),
                median_ms=statistics.median(timings),
                p95_ms=timings[math.ceil(0.95 * len(timings)) - 1], rows=rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    parser.add_argument("--seed", type=int, default=5901)
    args = parser.parse_args()
    report = benchmark(args.seed)
    with args.report.open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2)
        file.write("\n")
    print(f"{report['passed']}/{report['total']} p95 {report['p95_ms']:.2f} ms")
    return int(report["passed"] != report["total"])


if __name__ == "__main__":
    raise SystemExit(main())
