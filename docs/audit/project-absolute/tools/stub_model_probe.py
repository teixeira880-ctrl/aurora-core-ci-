"""SIMULATED model probe. Replaces Ollama with a stub on 127.0.0.1:11434 (the Core hardcodes that port,
server/main.py:43) and measures, without real inference:
  E. whether a slow chat request delays or rejects a deterministic calculation;
  F. end-to-end: the stub "parses" 18 mm as thickness_cm=18 and we observe what /v1/aurora/run returns;
  G. whether a key limited to scope 'orchestrate' and model 'aurora-fast' reaches chat on 'aurora-pro' via /v1/aurora/run.
Requires port 11434 to be free. Results are labelled SIMULATED: the stub is not a model.
"""
import asyncio, json, os, secrets, socket, subprocess, sys, tempfile, textwrap, time
from pathlib import Path
import httpx

ROOT = Path(__file__).resolve().parents[4]

STUB = textwrap.dedent('''
import asyncio, json, sys
from fastapi import FastAPI, Request
import uvicorn
LOG = sys.argv[1]
app = FastAPI()
@app.get("/api/tags")
async def tags(): return {"models": [{"name": "granite3.3:2b"}, {"name": "qwen3:4b-instruct-2507-q4_K_M"}]}
@app.post("/v1/chat/completions")
async def chat(r: Request):
    b = await r.json(); text = json.dumps(b.get("messages"))
    open(LOG, "a").write(json.dumps({"model": b.get("model")}) + "\\n")
    if "SLOW" in text: await asyncio.sleep(15)
    content = json.dumps({"area_m2": 240, "thickness_cm": 18, "extra_percent": 0}) if b.get("response_format") else "resposta simulada"
    return {"id": "x", "object": "chat.completion", "model": b.get("model"), "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": content}}],
            "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}
uvicorn.run(app, host="127.0.0.1", port=11434, log_level="warning")
''')


def free():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


async def main():
    out = {"classification": "SIMULATED (stub model on 11434; no real inference)"}
    with tempfile.TemporaryDirectory(prefix="aurora-stub-") as w:
        w = Path(w); (w / "data").mkdir(); (w / "stub.py").write_text(STUB); mlog = w / "models.log"
        pc, pg, pw = free(), free(), free()
        key, wt = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("AUA_", "AURORA_", "PYTHON"))}
        env.update(AUA_ROOT=str(ROOT), AUA_DATA=str(w / "data"), AUA_LOGS=str(w / "logs"), AURORA_API_KEY=key, AUA_CORE_KEY=key,
                   AUA_WORKER_TOKEN=wt, AUA_CORE_URL=f"http://127.0.0.1:{pc}", AUA_WORKER_URL=f"http://127.0.0.1:{pw}",
                   AUA_GATEWAY_PORT=str(pg), AUA_WORKER_PORT=str(pw))

        def mk(scopes, **o):
            code = ("import sys,json; sys.path.insert(0,'aurora_unified'); import keystore; "
                    "print(keystore.create('stub', scopes=sys.argv[1].split(','), **json.loads(sys.argv[2]))[0])")
            return subprocess.check_output([sys.executable, "-B", "-c", code, scopes, json.dumps(o)], env=env, cwd=ROOT, text=True, timeout=15).strip()
        k_all = mk("chat,calc,orchestrate", max_conc=8, rate_chat=1000)
        k_calc = mk("calc", max_conc=8, rate_chat=1000)
        k_orch = mk("orchestrate", models=["aurora-fast"], max_conc=8, rate_chat=1000)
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
                calc = {"operation": "concrete_volume", "inputs": {"area_m2": 240, "thickness_cm": 18, "extra_percent": 7}}

                # E. calculation latency while slow chats hold the single inference slot
                t0 = time.perf_counter(); base = await c.post(G + "/v1/calculations", headers=A(k_calc), json=calc); idle_ms = (time.perf_counter() - t0) * 1000
                slow = [asyncio.ensure_future(c.post(G + "/v1/chat/completions", headers=A(k_all), json={"model": "aurora-fast", "messages": [{"role": "user", "content": "SLOW %d" % i}]})) for i in range(2)]
                await asyncio.sleep(1.0)
                t0 = time.perf_counter(); during = await c.post(G + "/v1/calculations", headers=A(k_calc), json=calc); busy_ms = (time.perf_counter() - t0) * 1000
                sres = await asyncio.gather(*slow)
                out["E_calc_during_slow_chat"] = {"idle": {"status": base.status_code, "ms": round(idle_ms)},
                                                  "during_two_15s_chats": {"status": during.status_code, "ms": round(busy_ms), "body": during.text[:160]},
                                                  "slow_chat_status": [r.status_code for r in sres]}

                # F. 18 mm end to end (the stub returns thickness_cm=18)
                r = await c.post(G + "/v1/aurora/run", headers=A(k_all), json={"input": "Qual o volume de betão de uma laje com área 240 m2 e espessura 18 mm?"})
                j = r.json()
                out["F_unit_error_end_to_end"] = {"status": r.status_code, "run_status": j.get("status"), "deterministic": j.get("deterministic"),
                                                  "parsed": j.get("parsed"), "total_volume_m3": (j.get("result") or {}).get("total_volume_m3"),
                                                  "correct_volume_for_18mm_m3": "4.32", "answer": j.get("answer")}

                # G. scope/model restriction via /v1/aurora/run
                mlog.write_text("")
                direct = await c.post(G + "/v1/chat/completions", headers=A(k_orch), json={"model": "aurora-pro", "messages": [{"role": "user", "content": "ola"}]})
                run = await c.post(G + "/v1/aurora/run", headers=A(k_orch), json={"input": "Escreve um poema sobre betão."})
                models = [json.loads(x)["model"] for x in mlog.read_text().splitlines() if x]
                out["G_scope_model_bypass"] = {"key": "scopes=[orchestrate], models=[aurora-fast]",
                                               "direct_chat_aurora_pro_status": direct.status_code,
                                               "aurora_run_status": run.status_code, "aurora_run_plan": run.json().get("plan") if run.status_code == 200 else run.text[:120],
                                               "upstream_models_requested": models}
        finally:
            for p in procs: p.terminate()
            for p in procs:
                try: p.wait(6)
                except subprocess.TimeoutExpired: p.kill()
    print(json.dumps(out, indent=1, ensure_ascii=False))


asyncio.run(main())
