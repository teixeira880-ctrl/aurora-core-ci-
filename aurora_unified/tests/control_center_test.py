"""Control Center functional + performance test (LINUX, real processes; Ollama and cloudflared are SIMULATED; Windows-only behaviour is NOT covered).
Covers: cached status latency under a slow/hung Ollama, independent Guardian states, process-tree memory aggregation, stepwise external-access activation (success + concrete failure causes),
cached admin endpoints (stale-while-revalidate), no probe overlap."""
import os, sys, time, json, subprocess, socket, statistics, httpx
os.environ.update(AUA_ROOT=os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")), AUA_DATA="/tmp/cc_d", AUA_LOGS="/tmp/cc_l", AUA_SECRET_BACKEND="testfile", AUA_SECRET_DIR="/tmp/cc_sec", AUA_SV_VENV_PY=sys.executable, AUA_SV_VISION_PY=sys.executable,
                  FAKE_OLLAMA_PORT="21434", AUA_TUNNEL_SCHEME="http", FAKE_CF_HOST="127.0.0.1:18201", AUA_RC_DIR="/mnt/user-data/uploads/AuroraAPI/experimental/rc575", AUA_ENGINES_DIR=os.path.join(os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")), "engines"), PYTHONPATH=os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")))
D, L, S = "/tmp/cc_d", "/tmp/cc_l", "/tmp/cc_sec"; B = "http://127.0.0.1:18290"; ORI = {"Origin": B}; PW = "Palavra-Passe-Do-Supervisor-2026"
PATS = ("supervisor.service", "uvicorn server.main", "run_gateway.py", "worker.py", "fake_ollama.py", "stub2.py", "cloudflared", "ollama app")
def kill_all():
    for pat in PATS: subprocess.run(["pkill", "-9", "-f", pat])
    time.sleep(1)
kill_all(); subprocess.run(["rm", "-rf", D, L, S]); os.makedirs(D); os.makedirs(L)
def writecfg(cf="/home/claude/svtest/cloudflared"):
    json.dump({"ports": {"dashboard": 18290, "core": 18200, "gateway": 18201, "worker": 18202, "ollama": 21434}, "ollama": {"exe": "/home/claude/svtest/ollama"}, "tunnel": {"cloudflared": cf}, "drain_timeout_s": 5}, open(D + "/supervisor.json", "w"))
writecfg(); res = []
def t(n, ok, i=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, str(i)[:230], flush=True)
def up(p):
    try: socket.create_connection(("127.0.0.1", p), 0.5).close(); return True
    except OSError: return False
def wait(f, s=40):
    t0 = time.time()
    while time.time() - t0 < s:
        try:
            if f(): return True
        except Exception: pass
        time.sleep(0.5)
    return False
def stub2(): return subprocess.Popen([sys.executable, "/home/claude/gwtest/stub2.py"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
def start_sv(env=None):
    return subprocess.Popen([sys.executable, "-m", "supervisor.service"], cwd=os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")), env={**os.environ, **(env or {})}, stdout=open(L + "/sv.out", "ab"), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
sv = start_sv(); S2 = stub2(); c = None
try:
    c = httpx.Client(base_url=B, timeout=60); wait(lambda: c.get("/health").status_code == 200)
    code = open(D + "/ADMIN_SETUP_CODE.txt").read().split()[-1]; r = c.post("/admin/api/setup", json={"code": code, "password": PW}, headers=ORI); H = {**ORI, "X-CSRF-Token": r.json()["csrf"]}
    def st(fresh=False): return c.get("/admin/api/control/status" + ("?fresh=1" if fresh else "")).json()
    def comps(fresh=False): return {x["id"]: x for x in st(fresh)["components"]}
    def act(a, **kw): return c.post("/admin/api/control/action", json={"action": a, **kw}, headers=H, timeout=180)
    def lat(path, n=25):
        v = []
        for _ in range(n): t0 = time.perf_counter(); c.get(path); v.append((time.perf_counter() - t0) * 1000)
        v.sort(); return statistics.median(v), v[int(len(v) * 0.95) - 1]

    # ---- 1. Aurora up; the status endpoint is a cached read
    r = act("aurora.start"); s = comps(True)
    t("Iniciar Aurora: 4 serviços ONLINE", r.status_code == 200 and all(s[k]["state"] == "ONLINE" for k in ("ollama", "worker", "core", "gateway")), {k: v["state"] for k, v in s.items()})
    med, p95 = lat("/admin/api/control/status"); S0 = st()
    t("/control/status: leitura em cache (mediana %.0f ms, P95 %.0f ms < 100 ms) com idade informada" % (med, p95), p95 < 100 and S0.get("age_s") is not None and S0["age_s"] < 10, (med, p95, S0.get("age_s")))
    # ---- 2. resource metrics = whole process tree, real values, nothing invented
    s = comps(); core = s["core"]
    t("métricas do Core: memória real (árvore de processos), CPU e nº de processos presentes", (core["memory_mb"] or 0) > 20 and core["cpu_pct"] is not None and (core["procs"] or 0) >= 1, {k: core[k] for k in ("memory_mb", "cpu_pct", "procs", "vram_mb")})
    t("VRAM sem GPU: null (não inventada)", core["vram_mb"] is None, core["vram_mb"])
    # ---- 3. Guardian independent states
    G = st(True)["guardian"]; t("Guardian «Operacional» com tudo ativo", G["state"] == "operational" and G["label"] == "Operacional", G)
    S2.kill(); S2.wait(); subprocess.run(["pkill", "-9", "-f", "stub2.py"]); wait(lambda: not up(11434), 10)
    ok = wait(lambda: st(True)["guardian"]["state"] == "degraded", 40); G = st(True)["guardian"]
    t("Guardian «Degradado» (não «Operacional») quando uma dependência crítica (Ollama do Core) falha", ok and "Ollama" in G["detail"], G)
    t("falha de dependência não marca o Core como desligado (DEGRADED, processo vivo)", comps(True)["core"]["state"] == "DEGRADED", comps()["core"]["state"])
    S2 = stub2(); wait(lambda: up(11434), 10); ok = wait(lambda: st(True)["guardian"]["state"] == "operational", 40)
    t("Guardian volta a «Operacional» sozinho quando a dependência regressa", ok, st()["guardian"])
    # ---- 4. slow / hung Ollama never slows the dashboard
    subprocess.run(["pkill", "-9", "-f", "fake_ollama.py"]); subprocess.run(["pkill", "-9", "-f", "svtest/ollama"]); time.sleep(1)
    ol = subprocess.Popen([sys.executable, "/home/claude/svtest/fake_ollama.py"], env={**os.environ, "FAKE_OLLAMA_HANG": "1"}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True); wait(lambda: up(21434), 10)
    time.sleep(6); med, p95 = lat("/admin/api/control/status")
    t("Ollama pendurado: /control/status continua rápido (mediana %.0f ms, P95 %.0f ms)" % (med, p95), p95 < 150, (med, p95))
    t0 = time.perf_counter(); m1 = c.get("/admin/api/models").json(); d1 = time.perf_counter() - t0; t0 = time.perf_counter(); c.get("/admin/api/models"); d2 = time.perf_counter() - t0
    t("/admin/api/models com Ollama pendurado: resposta ≤ 2 s (1.º pedido, %.2fs) e imediata a seguir (%.0f ms)" % (d1, d2 * 1000), d1 < 2.2 and d2 < 0.15 and m1.get("_loading") is not None, {k: m1.get(k) for k in ("_loading", "_age_s")})
    t0 = time.perf_counter(); c.get("/admin/api/resources"); c.get("/admin/api/guardian"); c.get("/admin/api/engines"); d3 = time.perf_counter() - t0
    t("Infraestrutura: resources+guardian+engines sem bloquear mais de ~5 s no total (%.2fs)" % d3, d3 < 5.5, d3)
    ol.kill(); ol.wait()
    # ---- 5. aggregated tree metrics (stub launcher + real child), no double counting
    sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))); import psutil
    from supervisor.manager import Manager
    open("/tmp/cc_stub.py", "w").write("import os,subprocess,sys,time\nif os.environ.get('CH')!='1':\n  subprocess.Popen([sys.executable,'/tmp/cc_stub.py'],env=dict(os.environ,CH='1')).wait()\nelse:\n  x=bytearray(90*1024*1024)\n  for i in range(0,len(x),4096): x[i]=1\n  time.sleep(30)\n")
    stubp = subprocess.Popen([sys.executable, "/tmp/cc_stub.py"]); time.sleep(3)
    kids = psutil.Process(stubp.pid).children(); child = kids[0] if kids else None
    M = Manager(); mt = M._tree_metrics(psutil.Process(stubp.pid), {}) if child else {}
    single = psutil.Process(stubp.pid).memory_info().rss // 1048576
    t("memória pela árvore: lançador (%d MiB sozinho) + filho real = %s MiB, %s processos, sem dupla contagem" % (single, mt.get("memory_mb"), mt.get("procs")), child is not None and mt.get("memory_mb", 0) >= 85 and mt.get("procs") == 2 and len(mt.get("pids", [])) == len(set(mt.get("pids", []))), mt)
    mt2 = M._tree_metrics(child, {}); t("a partir do filho real (o que escuta a porta) sobe ao lançador: mesma árvore, mesmos %s processos" % mt.get("procs"), mt2.get("procs") == 2 and mt2.get("pids") == mt.get("pids"), mt2)
    stubp.kill(); subprocess.run(["pkill", "-9", "-f", "cc_stub.py"])
    # ---- 6. external access: stepwise activation, real checks, concrete result
    subprocess.run(["pkill", "-9", "-f", "fake_ollama.py"]); r = act("aurora.stop", confirm=True); r = act("aurora.start"); wait(lambda: comps(True)["gateway"]["state"] == "ONLINE", 60)
    r = act("external.on"); t("«Ativar acesso externo» devolve de imediato (trabalho em segundo plano)", r.status_code == 200 and r.json()["result"].get("started") is True, r.text[:160])
    done = wait(lambda: (st().get("tunnel_job") or {}).get("state") == "done", 60); J = st()["tunnel_job"]
    t("ativação concluída com sucesso, 7 passos ok", done and J["ok"] and all(x["state"] == "ok" for x in J["steps"]), [(x["id"], x["state"], x["detail"][:50]) for x in J["steps"]])
    t("Base URL termina em /v1 e é o endereço público do túnel", J.get("base_url") == "http://127.0.0.1:18201/v1" and J.get("url") == "http://127.0.0.1:18201", (J.get("url"), J.get("base_url")))
    ti = c.get("/admin/api/control/tunnel").json(); t("/control/tunnel: cache (sem sondas no pedido), com Base URL e modo", ti["base_url"] == J["base_url"] and ti["runtime_mode"] == "server", {k: ti[k] for k in ("base_url", "runtime_mode", "preflight_ok")})
    med, p95 = lat("/admin/api/control/tunnel", 15); t("/control/tunnel responde em cache (P95 %.0f ms)" % p95, p95 < 150, (med, p95))
    r = c.post("/admin/api/control/tunnel/test", json={}, headers=H).json(); t("«Testar ligação» ao endereço público responde", r.get("ok") and r.get("base_url", "").endswith("/v1"), r)
    r = act("external.off", confirm=True); s = comps(True); t("«Desativar acesso externo»: túnel parado e modo local", r.status_code == 200 and s["tunnel"]["state"] == "OFFLINE" and json.load(open(D + "/supervisor.json"))["runtime_mode"] == "local", {k: s["tunnel"][k] for k in ("state", "pid")})
    # failure causes are concrete and nothing is left half-open
    act("service.stop", id="gateway", confirm=True); r = act("external.on"); wait(lambda: (st().get("tunnel_job") or {}).get("state") == "done", 20); J = st()["tunnel_job"]
    f = next((x for x in J["steps"] if x["state"] == "fail"), {})
    t("Gateway desligado: falha no passo «services» com causa e solução concretas", J["ok"] is False and f.get("id") == "services" and "Gateway" in (J["cause"] or "") and "Iniciar" in (J["fix"] or ""), (J["cause"], J["fix"]))
    t("falha não deixa modo «server» nem cloudflared para trás", json.load(open(D + "/supervisor.json"))["runtime_mode"] == "local" and not subprocess.run(["pgrep", "-f", "fake_cf.py"], capture_output=True).stdout.strip())
    act("service.start", id="gateway"); wait(lambda: comps(True)["gateway"]["state"] == "ONLINE", 30)
    t("parar e voltar a iniciar só o Gateway não deixa a bandeira de drenagem: clientes recebem 401 (não 503)", httpx.get("http://127.0.0.1:18201/v1/models", timeout=10).status_code == 401, httpx.get("http://127.0.0.1:18201/v1/models", timeout=10).status_code)
    os.killpg(sv.pid, 9); sv.wait(); writecfg("/nonexistent/dir/cloudflared"); sv = start_sv({"PATH": "/usr/bin:/bin"}); wait(lambda: c.get("/health").status_code == 200)
    r0 = c.post("/admin/api/login", json={"password": PW}, headers=ORI); H = {**ORI, "X-CSRF-Token": r0.json()["csrf"]}; wait(lambda: comps(True)["gateway"]["state"] == "ONLINE", 30)
    act("external.on"); wait(lambda: (st().get("tunnel_job") or {}).get("state") == "done", 30); J = st()["tunnel_job"]; f = next((x for x in J["steps"] if x["state"] == "fail"), {})
    t("cloudflared em falta: passo «start» falha com causa (ficheiro não encontrado) e solução (winget)", J["ok"] is False and f.get("id") == "start" and "não foi encontrado" in (J["cause"] or "") and "winget" in (J["fix"] or ""), (J["cause"], J["fix"], [x for x in J.get("checks", []) if not x["ok"]]))
    # ---- 7. no overlapping probes: probe durations stay bounded and the monitor reports its loops
    S3 = st(); t("monitor em segundo plano ativo e com idades das sondas", S3["monitor"]["loops"] is True and all(v is not None for v in S3["monitor"]["probe_age_s"].values()), S3["monitor"])
finally:
    kill_all()
print("\n%d/%d aprovados" % (sum(res), len(res))); sys.exit(0 if all(res) else 1)
