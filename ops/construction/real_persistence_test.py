"""Teste de persistência com INFERÊNCIA REAL (Ollama local) — Aurora Construction.

Fase 1 (gravar):    arranca Core + Gateway + worker, grava as unidades validadas na memória, desliga tudo.
Fase 2 (verificar): arranca tudo de novo (processos novos, mesma chave de teste), sem contexto,
                    faz as perguntas reformuladas com e sem memória e o cálculo da sapata.
Estado persistente em C:\\temp\\aurora-run (memória, chaves de teste). Nada é exposto fora de 127.0.0.1.
Uso: python aurora_real_test.py gravar | verificar
"""
import json, os, secrets, socket, subprocess, sys, time
from pathlib import Path
import httpx

ROOT = Path(r"C:\temp\aurora-core")
RUN = Path(r"C:\temp\aurora-run")
OUT = Path(__file__).resolve().parent
LABEL = "construction-test"
PY = sys.executable
sys.path.insert(0, str(ROOT / "ops" / "construction"))
import import_knowledge as ik  # noqa: E402


def log(m):
    line = time.strftime("%H:%M:%S") + "  " + m
    print(line, flush=True)
    with open(OUT / "real_test.log", "a", encoding="utf-8") as f: f.write(line + "\n")


def ports():
    ss = [socket.socket() for _ in range(3)]
    for s in ss: s.bind(("127.0.0.1", 0))
    p = dict(zip(("core", "gateway", "worker"), (s.getsockname()[1] for s in ss)))
    for s in ss: s.close()
    return p


def start():
    RUN.mkdir(exist_ok=True); (RUN / "data").mkdir(exist_ok=True)
    p = ports()
    core_key, wtok = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("AUA_", "AURORA_", "PYTHON"))}
    env.update(AUA_ROOT=str(ROOT), AUA_DATA=str(RUN / "data"), AUA_LOGS=str(RUN / "logs"), AUA_SECRET_DIR=str(RUN / "secrets"),
               AUA_SECRET_BACKEND="testfile", AURORA_API_KEY=core_key, AUA_CORE_KEY=core_key, AUA_WORKER_TOKEN=wtok,
               AUA_CORE_URL="http://127.0.0.1:%d" % p["core"], AUA_WORKER_URL="http://127.0.0.1:%d" % p["worker"],
               AUA_GATEWAY_PORT=str(p["gateway"]), AUA_WORKER_PORT=str(p["worker"]))
    kf = RUN / "secrets" / "chave_teste_local.txt"   # chave de TESTE, so loopback; a memoria pertence ao id desta chave
    if kf.exists():
        key = kf.read_text(encoding="ascii").strip(); novo = "reutilizada"
    else:
        key = subprocess.check_output([PY, "-B", "-c",
            "import sys; sys.path.insert(0,'aurora_unified'); import keystore; print(keystore.create(sys.argv[1],scopes=sys.argv[2:])[0])",
            LABEL, "calc", "chat", "orchestrate", "memory"], env=env, cwd=ROOT, text=True, timeout=20).strip()
        kf.parent.mkdir(parents=True, exist_ok=True); kf.write_text(key, encoding="ascii"); novo = "criada"
    cmds = {"core": ["-m", "uvicorn", "server.main:app", "--host", "127.0.0.1", "--port", str(p["core"])],
            "gateway": ["aurora_unified/run_gateway.py"], "worker": ["aurora_unified/worker.py"]}
    (RUN / "logs").mkdir(exist_ok=True)
    procs = {n: subprocess.Popen([PY, "-B", *c], cwd=ROOT, env=env, stdin=subprocess.DEVNULL,
                                 stdout=open(RUN / "logs" / (n + ".out"), "ab"), stderr=subprocess.STDOUT) for n, c in cmds.items()}
    c = httpx.Client(timeout=300, trust_env=False, headers={"Authorization": "Bearer " + key})
    base = "http://127.0.0.1:%d/v1" % p["gateway"]
    t0 = time.monotonic()
    while time.monotonic() - t0 < 60:
        try:
            if c.get(base.replace("/v1", "") + "/health").status_code == 200 and \
                    httpx.get("http://127.0.0.1:%d/live" % p["core"], trust_env=False).status_code == 200: break
        except httpx.HTTPError: pass
        time.sleep(.5)
    else:
        stop(procs); raise SystemExit("servicos nao arrancaram; ver C:\\temp\\aurora-run\\logs")
    log("servicos ativos (processos novos; chave de teste %s)" % novo)
    return procs, c, base


def stop(procs):
    for pr in procs.values(): pr.terminate()
    for pr in procs.values():
        try: pr.wait(timeout=8)
        except subprocess.TimeoutExpired: pr.kill()
    log("servicos desligados")


def post(c, base, path, body):
    t = time.monotonic(); r = c.post(base + path, json=body)
    return r, int((time.monotonic() - t) * 1000)


def main():
    phase = sys.argv[1] if len(sys.argv) > 1 else ""
    tags = [m["name"] for m in httpx.get("http://127.0.0.1:11434/api/tags", trust_env=False, timeout=10).json().get("models", [])]
    need = "qwen3:4b-instruct-2507-q4_K_M"
    log("== FASE %s | Ollama: %d modelos; %s: %s" % (phase.upper(), len(tags), need, "presente" if need in tags else "EM FALTA"))
    if need not in tags: raise SystemExit("modelo aurora-pro em falta no Ollama")
    procs, c, base = start()
    res = {"phase": phase, "time": time.strftime("%Y-%m-%d %H:%M:%S")}
    try:
        units = [json.loads(l) for l in (ROOT / "ops/construction/knowledge_v1.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
        ok = [u for u in units if u["estado_validacao"].startswith("VALIDADO")]
        if phase == "gravar":
            for u in ok:
                r, ms = post(c, base, "/aurora/memory", {"action": "put", "name": u["id"].lower(), "text": ik.note_text(u)})
                log("  put %s -> %d %s" % (u["id"].lower(), r.status_code, r.text[:80]))
            r, _ = post(c, base, "/aurora/memory", {"action": "list"}); log("  memoria: %s" % r.text)
            res["list"] = r.json()
        elif phase == "verificar":
            r, _ = post(c, base, "/aurora/memory", {"action": "list"}); log("  memoria apos reinicio: %s" % r.text)
            res["list"] = r.json(); res["probes"] = []
            for name, q, must in ik.PROBES:
                for mem in (True, False):
                    r, ms = post(c, base, "/aurora/run", {"input": q, "options": {"memory": mem}})
                    b = r.json(); ans = b.get("answer") or ""
                    used = [n["name"] for n in b.get("memory_used", [])]
                    v = b.get("validation", {})
                    passed = (must in ans) and v.get("references_grounded", False) and ((name in used) if mem else True)
                    res["probes"].append({"note": name, "memory": mem, "question": q, "expected": must, "ms": ms, "memory_used": used,
                                          "references_grounded": v.get("references_grounded"), "ungrounded": v.get("ungrounded_references", []),
                                          "contains_expected": must in ans, "passed": passed, "answer": ans})
                    log("  [%s] memoria=%s %dms usados=%s grounded=%s contem '%s'=%s" % ("PASSOU" if passed else "FALHOU", mem, ms, used,
                        v.get("references_grounded"), must, must in ans))
                    log("     resposta: " + ans.replace("\n", " ")[:300])
                    time.sleep(2)
            res["calc"] = []
            for q, exp in (("Calcula o volume de betão de uma sapata isolada de 1,80 m x 1,80 m x 0,50 m.", "1.62"),
                           ("Volume de betão para 4 sapatas de 1,20 x 1,20 x 0,40 m", "2.304")):
                r, ms = post(c, base, "/aurora/run", {"input": q}); b = r.json()
                tot = (b.get("result") or {}).get("total_volume_m3")
                good = b.get("status") == "completed" and tot is not None and float(tot) == float(exp)
                res["calc"].append({"question": q, "expected": exp, "total": tot, "ms": ms, "passed": good, "answer": b.get("answer")})
                log("  [%s] %s -> %s m3 (%dms)" % ("PASSOU" if good else "FALHOU", q, tot, ms))
            with_mem = [p for p in res["probes"] if p["memory"]]
            res["summary"] = {"persistencia_com_memoria": "%d/%d" % (sum(p["passed"] for p in with_mem), len(with_mem)),
                              "sem_memoria": "%d/%d" % (sum(p["passed"] for p in res["probes"] if not p["memory"]), len(with_mem)),
                              "calculo": "%d/%d" % (sum(x["passed"] for x in res["calc"]), len(res["calc"]))}
            log("RESUMO: %s" % json.dumps(res["summary"]))
    finally:
        stop(procs)
        (OUT / ("real_test_%s.json" % phase)).write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
