"""End-to-end chat conversations with REAL inference: Core (Guardian) + Unified gateway + worker in disposable state,
talking to whatever serves the Ollama address 127.0.0.1:11434 (Core's fixed address on this line).

With ops/dev/ollama_llamacpp_adapter.py there, the label is "real weights, CPU, container, non-production runtime".
With a real Ollama (e.g. on the Acer) it is a production-runtime run. Simple checks only; every answer is recorded
verbatim in the evidence file for review.

  python -B ops/e2e_conversations_real.py <evidence.json> [runtime_label]
"""
import contextlib, json, os, secrets, socket, subprocess, sys, tempfile, time
from pathlib import Path
import httpx

ROOT = Path(__file__).resolve().parents[1]


@contextlib.contextmanager
def stack(extra=None, setup=None):
    """Core + gateway + worker in disposable state. Yields (gateway_url, key_a, key_b, restart_gateway), plus a dict of
    extra keys when `extra` ({label: {"max_conc": 1, ...}}) is given. `setup(env)` runs before the services start; its
    return value is appended to what is yielded."""
    with tempfile.TemporaryDirectory(prefix="aurora-e2e-conv-") as work:
        root = Path(work); socks = [socket.socket() for _ in range(3)]
        for s in socks: s.bind(("127.0.0.1", 0))
        ports = dict(zip(("core", "gateway", "worker"), (s.getsockname()[1] for s in socks)))
        for s in socks: s.close()
        data = root / "data"; data.mkdir()
        core_key, worker_token = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("AUA_", "AURORA_", "PYTHON"))}
        env.update(AUA_ROOT=str(ROOT), AUA_DATA=str(data), AUA_LOGS=str(root / "logs"), AURORA_API_KEY=core_key, AUA_CORE_KEY=core_key,
                   AUA_WORKER_TOKEN=worker_token, AUA_CORE_URL="http://127.0.0.1:%d" % ports["core"],
                   AUA_WORKER_URL="http://127.0.0.1:%d" % ports["worker"], AUA_GATEWAY_PORT=str(ports["gateway"]), AUA_WORKER_PORT=str(ports["worker"]))

        def key(label, *scopes):
            return subprocess.check_output([sys.executable, "-B", "-c", "import sys; sys.path.insert(0,'aurora_unified'); import keystore; "
                                            "print(keystore.create(sys.argv[1], scopes=sys.argv[2:], rate_chat=60)[0])", label, *scopes],
                                           env=env, cwd=ROOT, text=True, timeout=15).strip()
        ka, kb = key("e2e-a", "chat", "orchestrate", "calc"), key("e2e-b", "chat")
        more = {lab: subprocess.check_output([sys.executable, "-B", "-c", "import sys, json; sys.path.insert(0,'aurora_unified'); import keystore; "
                                              "print(keystore.create(sys.argv[1], scopes=['chat'], rate_chat=60, **json.loads(sys.argv[2]))[0])", lab, json.dumps(o)],
                                             env=env, cwd=ROOT, text=True, timeout=15).strip() for lab, o in (extra or {}).items()}
        g = "http://127.0.0.1:%d" % ports["gateway"]
        prepared = setup(dict(env)) if setup else None
        procs = {}

        def start(name, cmd, log):
            procs[name] = subprocess.Popen([sys.executable, "-B", *cmd], cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                                           stdout=open(root / log, "wb"), stderr=subprocess.STDOUT)

        def wait_ready():
            t_end = time.monotonic() + 60
            while time.monotonic() < t_end:
                try:
                    if httpx.get(g + "/ready", headers={"Authorization": "Bearer " + ka}, trust_env=False).status_code == 200: return 200
                except httpx.RequestError: pass
                time.sleep(0.3)
            return 0

        def restart_gateway():
            procs["gateway"].terminate(); procs["gateway"].wait(10)
            start("gateway", ["aurora_unified/run_gateway.py"], "gateway2.log"); return wait_ready()
        try:
            start("core", ["-m", "uvicorn", "server.main:app", "--host", "127.0.0.1", "--port", str(ports["core"])], "core.log")
            start("gateway", ["aurora_unified/run_gateway.py"], "gateway.log")
            start("worker", ["aurora_unified/worker.py"], "worker.log")
            wait_ready()
            out = (g, ka, kb, restart_gateway, more) if extra is not None else (g, ka, kb, restart_gateway)
            yield out + (prepared,) if setup else out
        finally:
            for p in procs.values():
                p.terminate()
                try: p.wait(10)
                except subprocess.TimeoutExpired: p.kill()


def main(out, label):
    ev = {"runtime_label": label, "started": time.strftime("%Y-%m-%dT%H:%M:%S"), "checks": {}, "turns": []}
    with stack() as (g, ka, kb, restart_gateway):
        A = httpx.Client(base_url=g, headers={"Authorization": "Bearer " + ka}, timeout=600, trust_env=False)
        B = httpx.Client(base_url=g, headers={"Authorization": "Bearer " + kb}, timeout=60, trust_env=False)
        ev["checks"]["ready"] = A.get("/ready").status_code

        def turn(cid, text, **kw):
            t0 = time.monotonic(); r = A.post("/v1/conversations/%s/messages" % cid, json=dict(content=text, **kw))
            row = {"q": text, "status": r.status_code, "seconds": round(time.monotonic() - t0, 2)}
            if r.status_code == 200:
                j = r.json(); row.update(answer=j["content"], model=j["meta"].get("model"), mode=j["meta"].get("mode"), engines=j["meta"].get("engines"),
                                         usage=j.get("usage"), core_request_id=j["meta"].get("core_request_id"), message_id=j["message_id"], user_message_id=j["user_message_id"])
            else: row["error"] = r.text[:300]
            ev["turns"].append(row); return row

        cid = A.post("/v1/conversations", json={"mode": "fast", "instructions": "Responde em português de Portugal, de forma curta."}).json()["id"]
        t1 = turn(cid, "O meu número da sorte é 47. Diz-me apenas: entendido.")
        t2 = turn(cid, "Qual é o meu número da sorte? Responde só com o número.")
        ev["checks"]["context_recalled_47"] = "47" in (t2.get("answer") or "")
        t3 = turn(cid, "Quanto é 6 vezes 7? Responde só com o número.", parent_id=t1["message_id"])   # edit = new branch
        ev["checks"]["edit_branch_answer_has_42"] = "42" in (t3.get("answer") or "")
        ev["checks"]["regenerate_status"] = A.post("/v1/conversations/%s/regenerate" % cid, json={"message_id": t3["message_id"]}).status_code
        ev["checks"]["messages_kept"] = len(A.get("/v1/conversations/" + cid).json()["messages"])        # 2 + 2 + 2 + 1 = 7
        ev["checks"]["other_key_get"] = B.get("/v1/conversations/" + cid).status_code
        ev["checks"]["other_key_list_empty"] = B.get("/v1/conversations", params={"q": "sorte"}).json()["data"] == []
        cid2 = A.post("/v1/conversations", json={"mode": "auto"}).json()["id"]
        t5 = turn(cid2, "Explica numa frase o que é o betão armado.")
        ev["checks"]["pro_model_answered"] = t5["status"] == 200 and bool(t5.get("answer"))
        cid3 = A.post("/v1/conversations", json={"mode": "engineering"}).json()["id"]               # deterministic engines
        t6 = turn(cid3, "Volume de betão de uma laje com 240 m2 e 18 cm de espessura, com 7% de desperdício")
        ev["checks"]["engineering_has_46.224"] = "46.224" in (t6.get("answer") or "") or "46,224" in (t6.get("answer") or "")
        def runtime_stats():                                   # only the dev adapter has this; a real Ollama returns 404
            try: return httpx.get("http://127.0.0.1:11434/x/adapter-stats", timeout=5, trust_env=False).json()
            except Exception: return None
        before = runtime_stats()
        r = A.post("/v1/conversations/%s/messages" % cid2, json={"content": "Escreve um texto longo, com 400 palavras, sobre a história da construção em Portugal.", "async": True})
        tid = r.json()["id"]; time.sleep(3)
        ev["checks"]["cancel_status"] = A.delete("/v1/tasks/" + tid).json()["status"]
        time.sleep(3)
        after = runtime_stats()
        if before is not None and after is not None:
            ev["checks"]["runtime_aborted_generation"] = after.get("aborted", 0) - before.get("aborted", 0) >= 1
        ev["checks"]["after_cancel_roles"] = [m["role"] for m in A.get("/v1/conversations/" + cid2).json()["messages"]]
        t7 = turn(cid2, "Depois de cancelar: quanto é 2 + 2? Responde só com o número.")          # default send replaces the unanswered question
        ev["checks"]["after_cancel_next_turn_ok"] = t7["status"] == 200 and "4" in (t7.get("answer") or "")
        ev["checks"]["after_cancel_next_turn_seconds"] = t7["seconds"]
        ev["checks"]["gateway_restart_ready"] = restart_gateway()
        ev["checks"]["after_restart_messages"] = len(A.get("/v1/conversations/" + cid).json()["messages"])
        ev["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    Path(out).write_text(json.dumps(ev, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(ev["checks"], indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "unspecified runtime")
