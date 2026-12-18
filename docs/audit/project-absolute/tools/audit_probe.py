"""Independent audit probe (no model inference). Starts Core, Unified Gateway and worker in loopback with
disposable state, like ops/smoke_clone.py, then measures:
  A. calculation vectors against expected values derived independently with fractions.Fraction;
  B. whether invalid-key attempts from one client lock out a valid client (global failure counter);
  C. concurrency/latency of the deterministic calculation path (no inference);
  D. file isolation between two keys.
It does not modify production code or data. Run: python -B docs/audit/project-absolute/tools/audit_probe.py
"""
import asyncio, json, os, secrets, socket, statistics, subprocess, sys, tempfile, time
from fractions import Fraction
from pathlib import Path
import httpx

ROOT = Path(__file__).resolve().parents[4]


def ports(n):
    s = [socket.socket() for _ in range(n)]
    for x in s: x.bind(("127.0.0.1", 0))
    p = [x.getsockname()[1] for x in s]
    for x in s: x.close()
    return p


def expected(area, thick, extra):
    a, t, e = Fraction(str(area)), Fraction(str(thick)), Fraction(str(extra))
    return a * t / 100 * (1 + e / 100)


async def main():
    out = {}
    with tempfile.TemporaryDirectory(prefix="aurora-probe-") as w:
        w = Path(w); (w / "data").mkdir()
        pc, pg, pw = ports(3)
        key = secrets.token_urlsafe(32); wt = secrets.token_urlsafe(32)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("AUA_", "AURORA_", "PYTHON"))}
        env.update(AUA_ROOT=str(ROOT), AUA_DATA=str(w / "data"), AUA_LOGS=str(w / "logs"), AURORA_API_KEY=key,
                   AUA_CORE_KEY=key, AUA_WORKER_TOKEN=wt, AUA_CORE_URL=f"http://127.0.0.1:{pc}",
                   AUA_WORKER_URL=f"http://127.0.0.1:{pw}", AUA_GATEWAY_PORT=str(pg), AUA_WORKER_PORT=str(pw))

        def mk(scopes, **lim):
            code = ("import sys,json; sys.path.insert(0,'aurora_unified'); import keystore; "
                    "print(keystore.create('probe', scopes=sys.argv[1].split(','), **json.loads(sys.argv[2]))[0])")
            return subprocess.check_output([sys.executable, "-B", "-c", code, scopes, json.dumps(lim)],
                                           env=env, cwd=ROOT, text=True, timeout=15).strip()
        k_calc = mk("calc,files", max_conc=64, rate_chat=100000)
        k_b = mk("calc,files", max_conc=64, rate_chat=100000)
        k_default = mk("calc")
        procs = [subprocess.Popen([sys.executable, "-B", *c], cwd=ROOT, env=env, stdout=open(w / f"{i}.log", "wb"), stderr=subprocess.STDOUT)
                 for i, c in enumerate((["-m", "uvicorn", "server.main:app", "--host", "127.0.0.1", "--port", str(pc), "--log-level", "warning"],
                                        ["aurora_unified/run_gateway.py"], ["aurora_unified/worker.py"]))]
        G = f"http://127.0.0.1:{pg}"
        try:
            async with httpx.AsyncClient(timeout=30, trust_env=False) as c:
                for _ in range(150):
                    try:
                        if (await c.get(G + "/health", headers={"Authorization": "Bearer " + k_calc})).status_code == 200 and \
                           (await c.get(f"http://127.0.0.1:{pc}/live")).status_code == 200: break
                    except httpx.HTTPError: pass
                    await asyncio.sleep(.2)
                H = {"Authorization": "Bearer " + k_calc}

                # A. calculation vectors
                vec = [(240, 18, 7), (1, 1, 0), (0.1, 0.1, 0), (12.5, 20, 5), (1e6, 30, 10), ("100.10", "15.5", "2.5")]
                bad = [(0, 18, 0), (-1, 18, 0), (10, 0, 0), (10, 18, -5), ("NaN", 18, 0), ("Infinity", 18, 0),
                       ("abc", 18, 0), (True, 18, 0), (1e308, 1e308, 0), (10, 18, 1e6), (10, 5000, 0)]
                rows = []
                for a, t, e in vec + bad:
                    r = await c.post(G + "/v1/calculations", headers=H, json={"operation": "concrete_volume", "inputs": {"area_m2": a, "thickness_cm": t, "extra_percent": e}})
                    got = r.json().get("result", {}).get("total_volume_m3") if r.status_code == 200 else None
                    try: exp = str(float(expected(a, t, e))) if not isinstance(a, bool) else "n/a"
                    except Exception: exp = "invalid"
                    exact = None
                    if got is not None and exp not in ("invalid", "n/a"):
                        exact = Fraction(got) == expected(a, t, e)
                    rows.append({"inputs": [a, t, e], "status": r.status_code, "total_volume_m3": got, "independent_expected": exp, "exact_match": exact})
                out["A_calculation_vectors"] = rows

                # C. concurrency on the deterministic path (before B, which blocks the gateway for 60 s)
                async def one():
                    t0 = time.perf_counter()
                    r = await c.post(G + "/v1/calculations", headers=H, json={"operation": "concrete_volume", "inputs": {"area_m2": 240, "thickness_cm": 18, "extra_percent": 7}})
                    return r.status_code, (time.perf_counter() - t0) * 1000
                conc = {}
                for n in (1, 8, 32):
                    t0 = time.perf_counter(); res = await asyncio.gather(*[one() for _ in range(n * 4)]); el = time.perf_counter() - t0
                    lat = sorted(x[1] for x in res); codes = {}
                    for s, _ in res: codes[s] = codes.get(s, 0) + 1
                    conc[f"concurrency_{n}"] = {"requests": len(res), "status": codes, "p50_ms": round(statistics.median(lat), 1),
                                                "p95_ms": round(lat[int(len(lat) * .95) - 1], 1), "throughput_rps": round(len(res) / el, 1)}
                    await asyncio.sleep(1)
                rd = await asyncio.gather(*[c.post(G + "/v1/calculations", headers={"Authorization": "Bearer " + k_default}, json={"operation": "concrete_volume", "inputs": {"area_m2": 1, "thickness_cm": 1}}) for _ in range(12)])
                codes = {}
                for r in rd: codes[r.status_code] = codes.get(r.status_code, 0) + 1
                conc["default_key_limits_12_parallel"] = codes
                out["C_concurrency_no_inference"] = conc

                # D. file isolation between keys
                up = await c.post(G + "/v1/files", headers=H, json={"filename": "a.txt", "data_base64": "b2xh"})
                fid = up.json().get("id")
                other = await c.get(G + f"/v1/files/{fid}", headers={"Authorization": "Bearer " + k_b})
                own = await c.get(G + f"/v1/files/{fid}", headers=H)
                out["D_file_isolation"] = {"upload": up.status_code, "owner_read": own.status_code, "other_key_read": other.status_code}

                # B. global failed-auth counter: one client sends invalid keys, then a valid client tries
                before = (await c.get(G + "/v1/models", headers=H)).status_code
                codes = [(await c.get(G + "/v1/models", headers={"Authorization": "Bearer invalid-" + str(i)})).status_code for i in range(31)]
                after = await c.get(G + "/v1/models", headers=H)
                out["B_global_auth_lockout"] = {"valid_before": before, "invalid_attempts": len(codes), "last_invalid_status": codes[-1],
                                                "valid_key_after": after.status_code, "valid_key_after_body": after.text[:120]}
        finally:
            for p in procs: p.terminate()
            for p in procs:
                try: p.wait(6)
                except subprocess.TimeoutExpired: p.kill()
    print(json.dumps(out, indent=1, ensure_ascii=False))


asyncio.run(main())
