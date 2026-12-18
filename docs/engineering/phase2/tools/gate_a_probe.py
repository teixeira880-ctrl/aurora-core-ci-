"""Quality gate A, full stack (real Core + Unified Gateway + worker processes, loopback, disposable state).
The model is a STUB on 127.0.0.1:11434 (the Core still hardcodes that port, finding F06): every LLM answer below is
SCRIPTED, so results prove gateway/orchestrator/validator behaviour, never model quality. Volumes are computed by the
real Core (server/compute.py). Requires port 11434 to be free. Usage: python -B gate_a_probe.py > out.json
Stub script (by marker in the user text):
  "180 mm"      -> correct new-schema reading (area 240 m2, thickness 180 mm)
  "18 mm"       -> correct new-schema reading of 18 mm (out of range unless confirmed)
  "WRONGUNIT"   -> thickness read as 180 cm while the text says 180 mm
  otherwise     -> the OLD unit-less answer from the audit probe (area_m2=240, thickness_cm=18)
  "SLOW"        -> chat that takes 15 s
"""
from decimal import Decimal
import asyncio, json, os, secrets, socket, subprocess, sys, tempfile, textwrap, time
from pathlib import Path
import httpx

ROOT = Path(__file__).resolve().parents[4]
STUB = textwrap.dedent('''
from decimal import Decimal
import asyncio, json, sys
from fastapi import FastAPI, Request
import uvicorn
LOG = sys.argv[1]
app = FastAPI()
@app.get("/api/tags")
async def tags(): return {"models": [{"name": "granite3.3:2b"}, {"name": "qwen3:4b-instruct-2507-q4_K_M"}]}
@app.post("/v1/chat/completions")
async def chat(r: Request):
    b = await r.json(); text = json.dumps(b.get("messages"), ensure_ascii=False)
    open(LOG, "a").write(json.dumps({"model": b.get("model")}) + "\\n")
    if "SLOW" in text: await asyncio.sleep(15)
    if not b.get("response_format"): content = "resposta simulada"
    elif "WRONGUNIT" in text: content = json.dumps({"area": {"value": "240", "unit": "m2"}, "thickness": {"value": "180", "unit": "cm"}})
    elif "180 mm" in text: content = json.dumps({"area": {"value": "240", "unit": "m2"}, "thickness": {"value": "180", "unit": "mm"}, "waste": None})
    elif "18 mm" in text and "NEWSCHEMA" in text: content = json.dumps({"area": {"value": "240", "unit": "m2"}, "thickness": {"value": "18", "unit": "mm"}})
    else: content = json.dumps({"area_m2": 240, "thickness_cm": 18, "extra_percent": 0})
    return {"id": "x", "object": "chat.completion", "model": b.get("model"), "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": content}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}
uvicorn.run(app, host="127.0.0.1", port=11434, log_level="warning")
''')


def free():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


async def main():
    out = {"classification": "SIMULATED model (scripted stub on 11434); real Core/Gateway/worker processes; no real inference"}
    with tempfile.TemporaryDirectory(prefix="aurora-gate-a-") as w:
        w = Path(w); (w / "data").mkdir(); (w / "stub.py").write_text(STUB); mlog = w / "models.log"
        pc, pg, pw = free(), free(), free()
        key, wt = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("AUA_", "AURORA_", "PYTHON"))}
        env.update(AUA_ROOT=str(ROOT), AUA_DATA=str(w / "data"), AUA_LOGS=str(w / "logs"), AURORA_API_KEY=key, AUA_CORE_KEY=key,
                   AUA_WORKER_TOKEN=wt, AUA_CORE_URL=f"http://127.0.0.1:{pc}", AUA_WORKER_URL=f"http://127.0.0.1:{pw}",
                   AUA_GATEWAY_PORT=str(pg), AUA_WORKER_PORT=str(pw))

        def mk(scopes, **o):
            code = ("import sys,json; sys.path.insert(0,'aurora_unified'); import keystore; "
                    "print(keystore.create('gate-a', scopes=sys.argv[1].split(','), **json.loads(sys.argv[2]))[0])")
            return subprocess.check_output([sys.executable, "-B", "-c", code, scopes, json.dumps(o)], env=env, cwd=ROOT, text=True, timeout=15).strip()
        k_all = mk("chat,calc,orchestrate", max_conc=8, rate_chat=1000)
        k_calc = mk("calc", max_conc=8, rate_chat=1000)
        k_orch = mk("orchestrate", models=["aurora-fast"], max_conc=8, rate_chat=1000)
        k_default = mk("calc")
        cmds = [[str(w / "stub.py"), str(mlog)],
                ["-m", "uvicorn", "server.main:app", "--host", "127.0.0.1", "--port", str(pc), "--log-level", "warning"],
                ["aurora_unified/run_gateway.py"], ["aurora_unified/worker.py"]]
        procs = [subprocess.Popen([sys.executable, "-B", *c], cwd=ROOT, env=env, stdout=open(w / f"p{i}.log", "wb"), stderr=subprocess.STDOUT) for i, c in enumerate(cmds)]
        G = f"http://127.0.0.1:{pg}"; A = lambda k: {"Authorization": "Bearer " + k}
        try:
            async with httpx.AsyncClient(timeout=60, trust_env=False) as c:
                for _ in range(150):
                    try:
                        if (await c.get(G + "/ready", headers=A(k_all))).status_code == 200: break
                    except httpx.HTTPError: pass
                    await asyncio.sleep(.2)

                async def run(text, opts=None, k=k_all):
                    r = await c.post(G + "/v1/aurora/run", headers=A(k), json={"input": text, "options": opts or {}})
                    j = r.json()
                    return {"http": r.status_code, "status": j.get("status"), "deterministic": j.get("deterministic"),
                            "total_volume_m3": (j.get("result") or {}).get("total_volume_m3"), "reason": (j.get("validation") or {}).get("reason"),
                            "answer": (j.get("answer") or (j.get("error") or {}).get("message") or "")[:200]}

                q = "Qual o volume de betão de uma laje com área 240 m2 e espessura %s?"
                out["F02_audit_probe_F_old_llm_answer_18mm"] = await run(q % "18 mm")
                out["F02_correct_180mm"] = await run(q % "180 mm")
                out["F02_llm_wrong_unit"] = await run(q % "180 mm WRONGUNIT")
                out["F02_18mm_new_schema"] = await run(q % "18 mm NEWSCHEMA")
                out["F02_18mm_new_schema_confirmed"] = await run(q % "18 mm NEWSCHEMA", {"confirm_out_of_range": True})
                out["F02_old_llm_answer_18mm_confirmed_must_not_bypass"] = await run(q % "18 mm", {"confirm_out_of_range": True})
                out["F02_pt_ambiguous_1.240"] = await run("Qual o volume de betão de uma laje com área 1.240 m2 e espessura 180 mm?")
                r = await c.post(G + "/v1/calculations", headers=A(k_calc), json={"operation": "concrete_volume", "inputs": {"area_m2": 10, "thickness_cm": 5000}})
                out["F02_direct_5000cm_warning_not_error"] = {"http": r.status_code, "total_volume_m3": (r.json().get("result") or {}).get("total_volume_m3"),
                                                              "warnings": [w.get("rule_id") or w.get("code") for w in (r.json().get("validation") or {}).get("warnings", [])]}

                mlog.write_text("")
                direct = await c.post(G + "/v1/chat/completions", headers=A(k_orch), json={"model": "aurora-pro", "messages": [{"role": "user", "content": "ola"}]})
                g = await c.post(G + "/v1/aurora/run", headers=A(k_orch), json={"input": "Escreve um poema sobre betão."})
                out["F03_audit_probe_G"] = {"direct_chat_aurora_pro": direct.status_code, "aurora_run": g.status_code,
                                            "error_code": (g.json().get("error") or {}).get("code"),
                                            "upstream_models_requested": [json.loads(x)["model"] for x in mlog.read_text().splitlines() if x]}

                before = (await c.get(G + "/v1/models", headers=A(k_all))).status_code
                codes = [(await c.get(G + "/v1/models", headers={"Authorization": "Bearer invalid-%d" % i})).status_code for i in range(31)]
                after = (await c.get(G + "/v1/models", headers=A(k_all))).status_code
                out["F01_audit_probe_B"] = {"valid_before": before, "invalid_401": codes.count(401), "invalid_429": codes.count(429), "valid_key_after": after}

                par = await asyncio.gather(*[c.post(G + "/v1/calculations", headers=A(k_default), json={"operation": "concrete_volume", "inputs": {"area_m2": 240, "thickness_cm": 18}}) for _ in range(12)])
                small = await c.post(G + "/v1/calculations", headers=A(k_calc), json={"operation": "concrete_volume", "inputs": {"area_m2": 1, "thickness_cm": 1}, "confirm_out_of_range": True})
                out["default_key_12_parallel_valid_inputs"] = {str(s): [r.status_code for r in par].count(s) for s in sorted({r.status_code for r in par})}
                out["F02_direct_1cm_confirmed"] = {"http": small.status_code, "total_volume_m3": (small.json().get("result") or {}).get("total_volume_m3")}

                vec = [(1, 1, 0), (0.1, 0.1, 0), (1000000.0, 30, 10), (10, 5000, 0)]
                out["F02_direct_formerly_200_vectors_with_confirm"] = []
                for a_, t_, e_ in vec:
                    r = await c.post(G + "/v1/calculations", headers=A(k_calc), json={"operation": "concrete_volume", "inputs": {"area_m2": a_, "thickness_cm": t_, "extra_percent": e_}, "confirm_out_of_range": True})
                    exp = Decimal(str(a_)) * Decimal(str(t_)) / 100 * (1 + Decimal(str(e_)) / 100)
                    got = (r.json().get("result") or {}).get("total_volume_m3")
                    out["F02_direct_formerly_200_vectors_with_confirm"].append({"inputs": [a_, t_, e_], "http": r.status_code, "total_volume_m3": got, "independent_expected": str(exp), "exact_match": got is not None and Decimal(got) == exp})

                calc = {"operation": "concrete_volume", "inputs": {"area_m2": 240, "thickness_cm": 18, "extra_percent": 7}}
                slow = [asyncio.ensure_future(c.post(G + "/v1/chat/completions", headers=A(k_all), json={"model": "aurora-fast", "messages": [{"role": "user", "content": "SLOW %d" % i}]})) for i in range(2)]
                await asyncio.sleep(1.0)
                t0 = time.perf_counter(); d = await c.post(G + "/v1/calculations", headers=A(k_calc), json=calc); ms = (time.perf_counter() - t0) * 1000
                await asyncio.gather(*slow)
                out["E_calc_during_slow_chat_UNCHANGED_stage_B"] = {"status": d.status_code, "ms": round(ms)}
        finally:
            for p in procs: p.terminate()
            for p in procs:
                try: p.wait(6)
                except subprocess.TimeoutExpired: p.kill()
    print(json.dumps(out, indent=1, ensure_ascii=False))


asyncio.run(main())
