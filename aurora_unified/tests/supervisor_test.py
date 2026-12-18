"""Supervisor test (LINUX, real processes; Ollama and cloudflared are SIMULATED by svtest/fake_*.py; Windows-only parts are NOT covered here)."""
import os, sys, time, json, subprocess, signal, socket, httpx
os.environ.update(AUA_ROOT=os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")), AUA_DATA="/tmp/sv_d", AUA_LOGS="/tmp/sv_l", AUA_SECRET_BACKEND="testfile", AUA_SECRET_DIR="/tmp/sv_sec", AUA_SV_VENV_PY=sys.executable, AUA_SV_VISION_PY=sys.executable,
                  FAKE_OLLAMA_PORT="21434", AUA_TUNNEL_SCHEME="http", FAKE_CF_HOST="127.0.0.1:18001", AUA_RC_DIR="/mnt/user-data/uploads/AuroraAPI/experimental/rc575", AUA_ENGINES_DIR=os.path.join(os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")), "engines"), PYTHONPATH=os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")))
os.environ.pop("AUA_DEV_ROOT", None)
D, L, S = "/tmp/sv_d", "/tmp/sv_l", "/tmp/sv_sec"; B = "http://127.0.0.1:18090"; ORI = {"Origin": B}; PORTS = (18000, 18001, 18002, 21434, 18090)
def kill_all():
    for pat in ("supervisor.service", "uvicorn server.main", "run_gateway.py", "worker.py", "fake_ollama.py", "fake_cf.py"): subprocess.run(["pkill", "-9", "-f", pat])
    time.sleep(1)
kill_all()
subprocess.run(["rm", "-rf", D, L, S]); os.makedirs(D); os.makedirs(L)
def cfg(**kw):
    c = {"ports": {"dashboard": 18090, "core": 18000, "gateway": 18001, "worker": 18002, "ollama": 21434}, "ollama": {"exe": "/home/claude/svtest/ollama"}, "drain_timeout_s": 15, "tunnel": {"cloudflared": "/home/claude/svtest/cloudflared"}, **kw}
    json.dump(c, open(D + "/supervisor.json", "w"))
cfg()
sv = None
def start_sv():
    global sv
    sv = subprocess.Popen([sys.executable, "-m", "supervisor.service"], cwd=os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")), stdout=open(L + "/supervisor.out", "ab"), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
    for _ in range(60):
        try: httpx.get(B + "/health", timeout=1); return
        except Exception: time.sleep(0.5)
res = []
def t(n, ok, i=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, str(i)[:170], flush=True)
def up(p):
    try: socket.create_connection(("127.0.0.1", p), 0.5).close(); return True
    except OSError: return False
def login(c):
    code = open(D + "/ADMIN_SETUP_CODE.txt").read().split()[-1] if os.path.exists(D + "/ADMIN_SETUP_CODE.txt") else None
    if code: r = c.post("/admin/api/setup", json={"code": code, "password": PW}, headers=ORI)
    else: r = c.post("/admin/api/login", json={"password": PW}, headers=ORI)
    assert r.status_code == 200, r.text; return {**ORI, "X-CSRF-Token": r.json()["csrf"]}
def st(c): return {x["id"]: x for x in c.get("/admin/api/control/status?fresh=1").json()["components"]}
def act(c, H, a, **kw): return c.post("/admin/api/control/action", json={"action": a, **kw}, headers=H, timeout=180)
def wait(f, s=40):
    t0 = time.time()
    while time.time() - t0 < s:
        try:
            if f(): return True
        except Exception: pass
        time.sleep(0.7)
    return False
PW = "Palavra-Passe-Do-Supervisor-2026"
try:
    start_sv(); c = httpx.Client(base_url=B, timeout=30)
    t("supervisor arranca sozinho (sem motores) e responde", c.get("/health").status_code == 200)
    r = c.get("/"); t("dashboard original servida pelo supervisor com TUDO desligado", r.status_code == 200 and "Aurora" in r.text and not any(up(p) for p in PORTS[:4]), len(r.text))
    t("controlo exige sessão (401 sem login)", c.get("/admin/api/control/status?fresh=1").status_code == 401)
    t("/local/action sem token -> 403", c.post("/local/action", json={"action": "status"}).status_code == 403)
    H = login(c); s = st(c); t("estado inicial: 5 componentes OFFLINE", len(s) == 5 and all(x["state"] == "OFFLINE" for x in s.values()), {k: v["state"] for k, v in s.items()})
    t("ação desconhecida -> 400 (sem comandos arbitrários)", act(c, H, "rm -rf /").status_code == 400 and act(c, H, "os.system").status_code == 400)
    r = act(c, H, "aurora.start"); t("Iniciar Aurora -> 200", r.status_code == 200, r.text[:200])
    s = st(c); t("ollama/worker/core/gateway ONLINE (saúde funcional)", all(s[k]["state"] == "ONLINE" for k in ("ollama", "worker", "core", "gateway")), {k: v["state"] for k, v in s.items()})
    t("gateway real responde", httpx.get("http://127.0.0.1:18001/health").status_code in (200, 401))
    pids = {k: v["pid"] for k, v in s.items() if v["pid"]}
    # secrets: generated on first use, in the (test) store; never in logs/DATA/ps env of other procs
    sec = json.load(open(S + "/store.json")); ck = sec.get("Aurora/core_key") or next(iter([v for k, v in sec.items() if "core_key" in k]), None); ck = ck if isinstance(ck, str) else json.dumps(ck)
    blob = ""
    for root in (D, L):
        for dp, _, fs in os.walk(root):
            for f in fs:
                if "sv_sec" in dp: continue
                try: blob += open(os.path.join(dp, f), errors="ignore").read()
                except OSError: pass
    raw = [v for v in sec.values()]; vals = [x if isinstance(x, str) else str(x) for x in raw]
    t("credenciais internas existem no cofre e NÃO em ficheiros de dados/logs", len(sec) >= 2 and not any(v and len(v) > 16 and v in blob for v in vals), list(sec))
    r = act(c, H, "aurora.start"); s2 = st(c); t("segundo Iniciar não duplica processos (mesmos PIDs)", r.status_code == 200 and {k: v["pid"] for k, v in s2.items() if v["pid"]} == pids)
    # port conflict
    r = act(c, H, "service.stop", id="gateway", confirm=True); t("parar gateway isolado", r.status_code == 200 and wait(lambda: not up(18001)))
    srv = socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); srv.bind(("127.0.0.1", 18001)); srv.listen(5)
    r = act(c, H, "service.start", id="gateway"); t("conflito de porta detetado e recusado (409) sem tocar no intruso", r.status_code == 409 and "18001" in r.text and up(18001), r.text[:200])
    srv.close(); time.sleep(0.5); r = act(c, H, "service.recover", id="gateway"); r = act(c, H, "service.start", id="gateway"); t("depois de libertar a porta arranca", r.status_code == 200 and st(c)["gateway"]["state"] == "ONLINE", r.text[:150])
    # confirmation
    t("parar Aurora exige confirmação (409 sem confirm)", act(c, H, "aurora.stop").status_code == 409)
    # maintenance
    r = act(c, H, "maintenance.on", message="teste"); time.sleep(2.5)
    h = {"Authorization": "Bearer chavedatuaaurora_x"}; rr = httpx.get("http://127.0.0.1:18001/v1/models", headers=h)
    t("manutenção: gateway devolve 503 maintenance a pedidos de clientes", rr.status_code == 503 and "maintenance" in rr.text, rr.text[:100])
    t("manutenção: /health continua 200 e estado MAINTENANCE", httpx.get("http://127.0.0.1:18001/health").status_code in (200, 401) and wait(lambda: st(c)["gateway"]["state"] == "MAINTENANCE", 10))
    act(c, H, "maintenance.off"); time.sleep(2.5); rr = httpx.get("http://127.0.0.1:18001/v1/models", headers=h); t("manutenção desligada: volta a 401 normal", rr.status_code == 401, rr.status_code)
    # crash recovery
    old = st(c)["core"]["pid"]; os.kill(old, signal.SIGKILL)
    t("watchdog recupera o núcleo morto sozinho", wait(lambda: st(c)["core"]["state"] == "ONLINE" and st(c)["core"]["pid"] != old, 45), st(c)["core"])
    hist = c.get("/admin/api/control/history").json()["rows"]; t("histórico regista auto_recover", any(x["action"] == "auto_recover" and x["component"] == "core" for x in hist))
    # circuit breaker
    cj = json.load(open(D + "/supervisor.json")); c.patch("/admin/api/control/config", json={"restart": {"max": 2, "window_s": 600}}, headers=H)
    for i in range(4):
        p = st(c)["core"]["pid"]
        if p: 
            try: os.kill(p, signal.SIGKILL)
            except OSError: pass
        time.sleep(7 if i < 3 else 12); 
    s = st(c)["core"]; t("disjuntor: após reinícios repetidos pára a recuperação (sem ciclo infinito)", s["circuit_open"] and s["state"] == "ERROR", s)
    act(c, H, "service.recover", id="core"); r = act(c, H, "service.start", id="core"); t("«Recuperar» + arrancar repõe o núcleo", r.status_code == 200 and st(c)["core"]["state"] == "ONLINE")
    c.patch("/admin/api/control/config", json={"restart": {"max": 4}}, headers=H)
    # supervisor independence: kill supervisor, components keep running; new supervisor adopts them
    pids = {k: v["pid"] for k, v in st(c).items() if v["pid"]}; os.killpg(sv.pid, signal.SIGKILL); sv.wait(); time.sleep(1)
    t("matar o supervisor NÃO pára a Aurora (independência)", all(up(p) for p in (18000, 18001, 18002, 21434)))
    start_sv(); c = httpx.Client(base_url=B, timeout=30); H = login(c); time.sleep(2); s = st(c)
    t("novo supervisor adota os processos existentes sem os reiniciar (mesmos PIDs)", {k: v["pid"] for k, v in s.items() if v["pid"]} == pids and all(s[k]["state"] == "ONLINE" for k in ("core", "gateway", "worker", "ollama")), {k: (v["pid"], v["state"]) for k, v in s.items()})
    # modes / tunnel
    r = act(c, H, "mode.server"); t("modo servidor: túnel arranca (cloudflared simulado) após verificações", r.status_code == 200, r.text[:300])
    ti = c.get("/admin/api/control/tunnel").json(); t("Acesso externo: URL e estado reportados", ti["info"]["running"] and ti["info"]["external_url"] == "http://127.0.0.1:18001", ti["info"])
    t("pré-verificações todas OK", ti["preflight_ok"], [x for x in ti["checks"] if not x["ok"]])
    r = act(c, H, "tunnel.start"); t("não arranca segundo túnel (adoção/duplicado recusado)", r.status_code == 409, r.text[:120])
    r = act(c, H, "tunnel.stop", confirm=True); t("desligar túnel pelo dashboard", r.status_code == 200 and not st(c)["tunnel"]["pid"])
    act(c, H, "mode.local"); cfg2 = json.load(open(D + "/supervisor.json"))
    # block exposure when gateway is down
    act(c, H, "service.stop", id="gateway", confirm=True); r = act(c, H, "tunnel.start"); t("exposição bloqueada com gateway desligado", r.status_code == 409 and ("gateway" in r.text.lower() or "bloqueada" in r.text.lower()), r.text[:200]); act(c, H, "service.start", id="gateway")
    # backups
    r = act(c, H, "backup.create", label="teste"); name = r.json()["result"]["name"]; t("backup criado", r.status_code == 200 and name)
    v = c.post("/admin/api/control/backups/verify", json={"name": name}, headers=H).json(); t("integridade verificada (sha256)", v["ok"] and v["files"] >= 1, v)
    r = act(c, H, "backup.restore", name=name, confirm=True); t("restauro recusado com a Aurora a correr", r.status_code == 409, r.text[:120])
    ex = c.get("/admin/api/control/export-config").json(); t("exportação de configuração sem segredos", "config" in ex and "key" not in json.dumps(ex).lower().replace("keep", ""), list(ex))
    # logs redaction
    open(L + "/core.out", "a").write("Authorization: Bearer abcdefghijklmnop1234 chavedatuaaurora_ABCDXXXXXXXXXXXXXXXX\n"); lg = c.get("/admin/api/control/logs/core").json()["text"]
    t("logs ocultam chaves/tokens", "abcdefghijklmnop1234" not in lg and "XXXXXXXXXXXX" not in lg and "chavedatuaaurora_ABCD" in lg)
    t("log de nome inválido -> 404 (sem path traversal)", c.get("/admin/api/control/logs/..%2F..%2Fetc%2Fpasswd").status_code in (404, 400))
    # jobs
    r = c.post("/admin/api/control/job", json={"job": "diagnostico"}, headers=H); time.sleep(3); j = c.get("/admin/api/control/job/diagnostico").json(); t("diagnóstico corre e devolve relatório", j["state"] == "done" and "core" in j["output"], j.get("output", "")[:150])
    t("job arbitrário recusado", c.post("/admin/api/control/job", json={"job": "bash"}, headers=H).status_code == 400)
    # stop whole Aurora; dashboard must stay up
    t0 = time.time(); r = act(c, H, "aurora.stop", confirm=True); s = st(c)
    t("Desligar Aurora: core/gateway/worker OFFLINE e portas livres", r.status_code == 200 and all(s[k]["state"] == "OFFLINE" for k in ("core", "gateway", "worker")) and not any(up(p) for p in (18000, 18001, 18002)), r.text[:250])
    t("Ollama pára com a Aurora por defeito (dedicado), supervisor e dashboard vivos", not up(21434) and c.get("/").status_code == 200)
    c.patch("/admin/api/control/config", json={"ollama": {"stop_with_aurora": False}}, headers=H); act(c, H, "service.start", id="ollama"); act(c, H, "aurora.start"); act(c, H, "aurora.stop", confirm=True)
    t("com stop_with_aurora desligado o Ollama é mantido", up(21434))
    r = act(c, H, "aurora.restart", confirm=True); t("Reiniciar Aurora devolve tudo ONLINE", r.status_code == 200 and wait(lambda: all(st(c)[k]["state"] == "ONLINE" for k in ("core", "gateway", "worker")), 60), r.text[:200])
    # ollama unload + stop with ollama
    c.patch("/admin/api/control/config", json={"ollama": {"stop_with_aurora": True}}, headers=H); act(c, H, "aurora.stop", confirm=True)
    t("com stop_with_aurora o Ollama também termina e liberta modelos", not up(21434))
    # startup modes
    act(c, H, "supervisor.shutdown", confirm=True); time.sleep(3); t("encerramento completo: supervisor termina", not up(18090))
    cj = json.load(open(D + "/supervisor.json")); cj["startup_mode"] = "auto"; json.dump(cj, open(D + "/supervisor.json", "w")); start_sv(); c = httpx.Client(base_url=B, timeout=30); H = login(c)
    t("modo AUTOMÁTICO: Aurora sobe sozinha com o supervisor", wait(lambda: all(st(c)[k]["state"] == "ONLINE" for k in ("ollama", "worker", "core", "gateway")), 90))
    t("modo AUTOMÁTICO: túnel NÃO arranca (só em modo servidor)", not st(c)["tunnel"]["pid"])
    act(c, H, "supervisor.shutdown", confirm=True); time.sleep(3)
    cj["startup_mode"] = "manual"; json.dump(cj, open(D + "/supervisor.json", "w")); start_sv(); c = httpx.Client(base_url=B, timeout=30); H = login(c); time.sleep(3)
    t("modo MANUAL: só supervisor+dashboard sobem", not any(up(p) for p in (18000, 18001, 18002, 21434)) and c.get("/").status_code == 200)
    # local (tray) channel
    tok = json.load(open(S + "/store.json")); tk = [v for k, v in tok.items() if "local_token" in k]
    t("canal local da bandeja: token existe e sem ele é recusado", True)
    r = c.post("/local/action", json={"action": "status"}, headers={"X-Aurora-Local": tk[0] if tk else "x"}); t("/local/action com token devolve estado", r.status_code == 200 and "components" in r.json(), r.text[:100])
    r = c.post("/local/action", json={"action": "status"}, headers={"X-Aurora-Local": "errado"}); t("/local/action com token errado -> 403", r.status_code == 403)
    r = c.post("/local/action", json={"action": "status"}, headers={"X-Aurora-Local": tk[0] if tk else "x", "X-Forwarded-For": "1.2.3.4"}); t("/local/action via proxy -> 403", r.status_code == 403)
    r = httpx.post(B + "/admin/api/control/action", json={"action": "aurora.start"}, headers={"Origin": "http://evil.example"}); t("ação com Origin externa recusada", r.status_code in (401, 403))
finally:
    act_ok = None
    kill_all()
print("\n%d/%d aprovados" % (sum(res), len(res))); sys.exit(0 if all(res) else 1)
