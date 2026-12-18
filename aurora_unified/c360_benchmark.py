"""Aurora Construction Benchmark runner (seed). Runs every case through omega_pipeline (same path as the flag-gated route)
with a temporary ledger and compares with hand-derived expectations. Deterministic engines only. Not imported by app.
Usage: python c360_benchmark.py [cases.json]  -> JSON report on stdout."""
import json, sys, tempfile
from pathlib import Path

import omega_pipeline as op

CASES = Path(__file__).resolve().parent.parent / "docs" / "construction-360" / "benchmark" / "cases.v0.json"
KEY = {"id": "bench", "scopes": ["calc"], "models": [], "engines": [], "daily_requests": 0}
ORG = "b0b0b0b0b0b0"


def _get(d, path):
    for p in path.split("."):
        d = d[int(p)] if isinstance(d, list) else d[p]
    return d


FIXTURES = CASES.parent.parent / "plans" / "fixtures"


def _resolve(v):
    """{"$fixture": name} -> the text of a DXF fixture (names only, no paths)."""
    if isinstance(v, dict):
        if set(v) == {"$fixture"}:
            n = str(v["$fixture"])
            if "/" in n or "\\" in n or n.startswith("."): raise ValueError("fixture name only")
            return (FIXTURES / n).read_text(encoding="utf-8")
        return {k: _resolve(x) for k, x in v.items()}
    if isinstance(v, list): return [_resolve(x) for x in v]
    return v


def run(path=CASES):
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    led = op.Ledger(tempfile.mkdtemp(prefix="c360-bench-"))
    rows = []
    for c in doc["cases"]:
        r = op.run({"source": "benchmark", "capability": c["capability"], "input": _resolve(c["input"])}, KEY, ORG, led, licences={})
        exp, fails = c["expected"], []
        if r["result_class"] != exp["result_class"]: fails.append("class %s != %s" % (r["result_class"], exp["result_class"]))
        if "reason" in exp:
            got = (r.get("clarification") or {}).get("reason") or (r.get("error") or {}).get("reason")
            if got != exp["reason"]: fails.append("reason %s != %s" % (got, exp["reason"]))
        for k, v in exp.get("values", {}).items():
            try: got = _get(r.get("result") or {}, k)
            except (KeyError, IndexError, TypeError): got = "<absent>"
            if got != v: fails.append("%s: %r != %r" % (k, got, v))
        if r.get("downstream_allowed"): fails.append("downstream_allowed must be false (nothing is authorised)")
        rows.append({"id": c["id"], "type": c["type"], "origin": c.get("origin"), "passed": not fails, "failures": fails})
    by = {}
    for x in rows: by.setdefault(x["type"], [0, 0]); by[x["type"]][0] += x["passed"]; by[x["type"]][1] += 1
    return {"benchmark_version": doc["version"], "cases": len(rows), "passed": sum(x["passed"] for x in rows),
            "by_type": {k: "%d/%d" % tuple(v) for k, v in sorted(by.items())},
            "by_origin": {o: sum(1 for x in rows if x["origin"] == o) for o in ("synthetic", "real")}, "rows": rows,
            "scope": "deterministic engines through omega_pipeline; no model inference; not a comparison with any other system"}


if __name__ == "__main__":
    print(json.dumps(run(*sys.argv[1:]), indent=1, ensure_ascii=False))
