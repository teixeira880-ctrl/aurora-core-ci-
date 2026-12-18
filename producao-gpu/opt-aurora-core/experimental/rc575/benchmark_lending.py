import argparse
import http.client
import json
import secrets
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

from rc_lending_lab import LendingServer, open_store


@contextmanager
def serve(store, token):
    with LendingServer(0, store, token) as server:
        worker = threading.Thread(target=server.serve_forever)
        worker.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            worker.join()


def request(port, method, path, token, body=None, *, timeout=10):
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    headers = {"Content-Type": "application/json"}
    if token is not None:
        headers["Authorization"] = f"Bearer {token}"
    try:
        connection.request(method, path, json.dumps(body) if body is not None else None, headers)
        reply = connection.getresponse()
        return reply.status, json.loads(reply.read())
    finally:
        connection.close()


def benchmark(folder):
    started = time.monotonic()
    evidence = {}
    token = secrets.token_urlsafe(32)

    def verify(case, result, condition):
        evidence[case] = {"observed": result, "passed": bool(condition)}

    with tempfile.TemporaryDirectory() as working:
        database = Path(working) / "inventory.sqlite"
        store = open_store(folder, database)
        with serve(store, token) as port:
            def action(revision, **fields):
                return request(port, "POST", "/v1/actions", token, {"revision": revision, "action": fields})

            status, details = request(port, "GET", "/v1/state", None)
            verify("scope_required", status, status == 401)
            status, details = request(port, "GET", "/v1/state", token)
            verify("initial_state", details, status == 200 and details.get("revision") == 0
                   and details["state"]["loans"] == {})
            status, details = action(0, op="bad")
            verify("unknown_action_rejected", (status, details), status == 400 and details.get("revision") == 0)
            status, details = action(0, op="checkout", id="a", sku="lamp", borrower="ana")
            verify("unknown_catalog_item", (status, details), status == 404 and details.get("revision") == 0)
            status, details = action(0, op="checkout", id="a", sku="camera", borrower=" ")
            verify("blank_borrower_rejected", (status, details), status == 400 and details.get("revision") == 0)
            status, details = action(0, op="checkout", id="a", sku="camera", borrower="ana", extra=True)
            verify("extra_field_rejected", (status, details), status == 400 and details.get("revision") == 0)
            status, details = action(0, op="checkout", id="a", sku="camera", borrower="ana")
            verify("first_checkout", (status, details), status == 201 and details.get("revision") == 1
                   and details.get("data", {}).get("loan") == {"sku": "camera", "borrower": "ana"})
            status, details = action(1, op="checkout", id="a", sku="tripod", borrower="rui")
            verify("duplicate_loan_id", (status, details), status == 409 and details.get("revision") == 1)
            status, details = action(1, op="checkout", id="b", sku="camera", borrower="rui")
            verify("capacity_enforced", (status, details), status == 409 and details.get("revision") == 1)
            status, details = action(0, op="return", id="a")
            verify("stale_revision_rejected", (status, details), status == 409 and details.get("revision") == 1)
            status, details = action(1, op="return", id="unknown")
            verify("unknown_loan_return", (status, details), status == 404 and details.get("revision") == 1)
        restarted = open_store(folder, database)
        with serve(restarted, token) as port:
            status, details = request(port, "GET", "/v1/state", token)
            verify("state_survives_server_restart", details, status == 200 and details.get("revision") == 1
                   and details["state"]["loans"] == {"a": {"sku": "camera", "borrower": "ana"}})
            status, details = action(1, op="return", id="a")
            verify("return_releases_capacity", (status, details), status == 200
                   and details.get("revision") == 2 and details.get("data", {}).get("returned") == "a")

            def concurrent(identifier):
                return action(2, op="checkout", id=identifier, sku="camera", borrower="rui")

            with ThreadPoolExecutor(max_workers=2) as pool:
                outcomes = list(pool.map(concurrent, ("x", "y")))
            verify("competing_checkouts_commit_once", outcomes,
                   sorted(status for status, _ in outcomes) == [201, 409])
            status, details = request(port, "GET", "/v1/state", token)
            loans = details["state"]["loans"]
            verify("final_state", details, status == 200 and details.get("revision") == 3
                   and len(loans) == 1 and next(iter(loans.values()))["sku"] == "camera")
    return dict(passed=sum(result["passed"] for result in evidence.values()), total=len(evidence),
                project=store.project.identifier, seconds=round(time.monotonic() - started, 3),
                checks=evidence)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("project", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    report = benchmark(args.project)
    with args.report.open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2)
        file.write("\n")
    print(f"{report['passed']}/{report['total']}")
    return int(report["passed"] != report["total"])


if __name__ == "__main__":
    raise SystemExit(main())
