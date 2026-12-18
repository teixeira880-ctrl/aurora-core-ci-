"""A/B/C benchmark harness (collection only). Runs the same suite against N arms and stores raw evidence for an independent QC session.
It does NOT score subjective quality. Automatic checks exist only where a case declares a deterministic `expect`.
Usage: run_bench.py --arm NAME=BASE_URL|API_KEY [--arm ...] [--suite file.jsonl] [--repeat N] [--out dir] [--timeout S]
Case format (JSONL): {"id","category","method","path","body","headers"?,"expect"?:{"status":200,"equals":{"a.b":"x"},"contains":"txt"}}"""
import argparse, hashlib, json, platform, sys, time
from pathlib import Path
import httpx


def dig(o, path):
    for p in path.split("."):
        o = o[int(p)] if isinstance(o, list) else o[p]
    return o


def check(resp, body, ex):
    if not ex: return None
    ok, why = True, []
    if "status" in ex and resp.status_code != ex["status"]: ok = False; why.append("status %s != %s" % (resp.status_code, ex["status"]))
    for k, v in (ex.get("equals") or {}).items():
        try:
            if dig(body, k) != v: ok = False; why.append("%s != %r" % (k, v))
        except (KeyError, IndexError, TypeError, ValueError): ok = False; why.append("%s missing" % k)
    if "contains" in ex and ex["contains"] not in resp.text: ok = False; why.append("missing text")
    return {"pass": ok, "why": why}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--arm", action="append", required=True); ap.add_argument("--suite", default=str(Path(__file__).parent / "suites" / "seed_suite.jsonl"))
    ap.add_argument("--repeat", type=int, default=1); ap.add_argument("--out", default=str(Path(__file__).parent / "results")); ap.add_argument("--timeout", type=float, default=300)
    a = ap.parse_args()
    suite_bytes = Path(a.suite).read_bytes(); cases = [json.loads(l) for l in suite_bytes.decode("utf-8").splitlines() if l.strip() and not l.startswith("#")]
    run_id = time.strftime("%Y%m%d-%H%M%S"); out = Path(a.out) / run_id; out.mkdir(parents=True, exist_ok=True)
    meta = {"run_id": run_id, "suite": a.suite, "suite_sha256": hashlib.sha256(suite_bytes).hexdigest(), "cases": len(cases), "repeat": a.repeat, "host": platform.node(), "python": sys.version.split()[0], "arms": {}}
    rows, summary = [], {}
    for arm in a.arm:
        name, rest = arm.split("=", 1); base, _, key = rest.partition("|"); base = base.rstrip("/")
        h = {"Authorization": "Bearer " + key} if key else {}
        try: meta["arms"][name] = {"base": base, "capabilities": httpx.get(base + "/v1/capabilities", headers=h, timeout=15).json() if key else None}
        except Exception as e: meta["arms"][name] = {"base": base, "capabilities_error": type(e).__name__}
        summary[name] = {"runs": 0, "http_ok": 0, "checked": 0, "check_pass": 0, "latency_s": []}
        for case in cases:
            for rep in range(a.repeat):
                t0 = time.monotonic()
                try:
                    r = httpx.request(case.get("method", "POST"), base + case["path"], json=case.get("body"), headers={**h, **case.get("headers", {})}, timeout=a.timeout)
                    dt = time.monotonic() - t0
                    try: body = r.json()
                    except ValueError: body = None
                    ck = check(r, body, case.get("expect"))
                    row = {"arm": name, "case": case["id"], "category": case.get("category"), "rep": rep, "status": r.status_code, "seconds": round(dt, 3), "request_id": r.headers.get("x-request-id"),
                           "core_request_id": r.headers.get("x-aurora-core-request-id"), "check": ck, "response": body if body is not None else r.text[:2000]}
                except Exception as e:
                    dt = time.monotonic() - t0; ck = None; row = {"arm": name, "case": case["id"], "category": case.get("category"), "rep": rep, "status": None, "seconds": round(dt, 3), "error": type(e).__name__}
                rows.append(row); s = summary[name]; s["runs"] += 1; s["latency_s"].append(row["seconds"])
                s["http_ok"] += 1 if row.get("status") and row["status"] < 400 else 0
                if ck: s["checked"] += 1; s["check_pass"] += 1 if ck["pass"] else 0
                time.sleep(0.2)
    for s in summary.values():
        l = sorted(s.pop("latency_s")); s["latency_median_s"] = l[len(l) // 2] if l else None; s["latency_max_s"] = l[-1] if l else None
    (out / "rows.jsonl").write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")
    (out / "meta.json").write_text(json.dumps({**meta, "summary": summary}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=2)); print("Resultados:", out)


if __name__ == "__main__":
    main()
