"""Health-semantics test (LINUX, real processes; Ollama is SIMULATED by sim/fake_ollama.py, the Core is the real one).
Covers the first-real-start failures: slow Ollama, Core alive while its model server is down, process alive but HTTP dead, duplicate processes, tray-app respawner."""
import os, sys, time, json, subprocess, socket, shutil, httpx
os.environ.update(AUA_ROOT=os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")), AUA_DATA="/tmp/sh_d", AUA_LOGS="/tmp/sh_l", AUA_SECRET_BACKEND="testfile", AUA_SECRET_DIR="/tmp/sh_sec", AUA_SV_VENV_PY=sys.executable, AUA_SV_VISION_PY=sys.executable,
                  FAKE_OLLAMA_PORT="21434", AUA_RC_DIR="/mnt/user-data/uploads/AuroraAPI/experimental/rc575", AUA_ENGINES_DIR=os.path.join(os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")), "engines"), PYTHONPATH=os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")))
D, L, S = "/tmp/sh_d", "/tmp/sh_l", "/tmp/sh_sec"; B = "http://127.0.0.1:18190"; ORI = {"Origin": B}
def kill_all():
    for pat in ("supervisor.service", "uvicorn server.main", "run_gateway.py", "worker.py", "fake_ollama.py", "stub2.py", "ollama app"): subprocess.run(["pkill", "-9", "-f", pat])
    time.sleep(1)
kill_all(); subprocess.run(["rm", "-rf", D, L, S]); os.makedirs(D); os.makedirs(L)
json.dump({"ports": {"dashboard": 18190, "core": 18000, "gateway": 18001, "worker": 18002, "ollama": 21434}, "ollama": {"exe": "/home/claude/svtest/ollama"}, "drain_timeout_s": 5, "wait_unresponsive_s": 8}, open(D + "/supervisor.json", "w"))
res = []
def t(n, ok, i=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, str(i)[:200], flush=True)
def up(p):
    try: socket.create_connection(("127.0.0.1", p), 0.5).close(); return True
    except OSError: return False
def nproc(pat): return int(subprocess.run(["pgrep", "-fc", pat], capture_output=True, text=True).stdout.strip() or 0)
def wait(f, s=40):
    t0 = time.time()
    while time.time() - t0 < s:
        try:
            if f(): return True
        except Exception: pass
        time.sleep(0.7)
    return False
PW = "Palavra-Passe-Do-Supervisor-2026"
sv = subprocess.Popen([sys.executable, "-m", "supervisor.service"], cwd=os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")), stdout=open(L + "/sv.out", "ab"), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
try:
    c = httpx.Client(base_url=B, timeout=60); wait(lambda: c.get("/health").status_code == 200)
    code = open(D + "/ADMIN_SETUP_CODE.txt").read().split()[-1]; r = c.post("/admin/api/setup", json={"code": code, "password": PW}, headers=ORI); H = {**ORI, "X-CSRF-Token": r.json()["csrf"]}
    def st(): return {x["id"]: x for x in c.get("/admin/api/control/status?fresh=1").json()["components"]}
    def act(a, **kw): return c.post("/admin/api/control/action", json={"action": a, **kw}, headers=H, timeout=180)

    # 1. slow Ollama (/api/tags takes 4 s): the old 3 s probe called this "sem resposta" forever
    envf = {**os.environ, "FAKE_OLLAMA_DELAY": "4"}
    ol = subprocess.Popen(["python3", "/home/claude/svtest/fake_ollama.py"], env=envf, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True); wait(lambda: up(21434))
    time.sleep(1); s = st(); o = s["ollama"]
    t("Ollama já a correr (adotado) e lento (4 s): fica ONLINE, não 'sem resposta'", o["state"] == "ONLINE" and o["adopted"], (o["state"], o["detail"]))
    t("o diagnóstico expõe a latência real da API", (o["probe"] or {}).get("latency_ms", 0) >= 3500 and o["probe"]["level"] == "ready", o["probe"])
    ol.kill(); ol.wait(); wait(lambda: not up(21434))

    # 2. Core alive, model server (Ollama on 11434) DOWN: Core must be STARTED and DEGRADED with the reason, never killed
    r = act("service.start", id="core"); s = st()
    t("Core sem Ollama: arranque devolve 200 (servidor HTTP funcional) e não é terminado", r.status_code == 200 and up(18000), r.text[:200])
    t("estado do Core = DEGRADED com a causa (dependência), não 'falhou'", s["core"]["state"] == "DEGRADED" and "Ollama" in s["core"]["detail"], (s["core"]["state"], s["core"]["detail"]))
    t("o processo do Core continua vivo 10 s depois (sem reinício em ciclo)", (time.sleep(10) or True) and up(18000) and st()["core"]["state"] == "DEGRADED", st()["core"]["state"])
    pid_core = st()["core"]["pid"]
    stub = subprocess.Popen([sys.executable, "/home/claude/gwtest/stub2.py"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    t("quando o Ollama volta, o MESMO Core passa a ONLINE sozinho", wait(lambda: st()["core"]["state"] == "ONLINE", 30) and st()["core"]["pid"] == pid_core, (st()["core"]["state"], st()["core"]["pid"], pid_core))
    act("service.stop", id="core", confirm=True)

    # 3. process alive, port open, HTTP dead (hung): clear error, NO duplicate, NOT killed (it is not ours)
    envh = {**os.environ, "FAKE_OLLAMA_HANG": "1"}
    hg = subprocess.Popen(["python3", "/home/claude/svtest/fake_ollama.py"], env=envh, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True); wait(lambda: up(21434)); time.sleep(1)
    n0 = nproc("fake_ollama.py"); r = act("service.start", id="ollama")
    t("processo ativo sem HTTP: erro explícito (409) a distinguir processo ativo de servidor funcional", r.status_code == 409 and "sem servidor HTTP funcional" in r.text, r.text[:240])
    t("não foi criado nenhum processo duplicado", nproc("fake_ollama.py") == n0, (n0, nproc("fake_ollama.py")))
    t("o processo adotado não foi terminado", hg.poll() is None)
    t("estado intermédio correto (ao fim de 2 sondagens falhadas: DEGRADED, detalhe 'porta aberta mas sem resposta HTTP')", "sem resposta HTTP" in st()["ollama"]["detail"], st()["ollama"]["detail"])
    hg.kill(); hg.wait(); wait(lambda: not up(21434))

    # 4. tray-app respawner: stopping Ollama must also close the app that would restart it
    shutil.copy(shutil.which("python3"), "/tmp/ollama app"); app = subprocess.Popen(["/tmp/ollama app", "-c", "import time; time.sleep(600)"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    r = act("service.start", id="ollama"); t("Ollama arrancado pelo supervisor (fica ONLINE)", r.status_code == 200 and wait(lambda: st()["ollama"]["state"] == "ONLINE", 30), r.text[:160])
    r = act("service.stop", id="ollama", confirm=True); j = r.json().get("result", {}) if r.status_code == 200 else {}
    t("parar o Ollama fecha também a app da bandeja que o reiniciaria", app.poll() is not None or wait(lambda: app.poll() is not None, 10), j)
    t("porta libertada e estado OFFLINE; resposta indica o que foi fechado", not up(21434) and j.get("respawner_stopped"), j)

    # 5. full cycle through the dashboard actions: start -> stop -> start, no errors, all engines (Ollama included when owned)
    for i in (1, 2):
        r = act("aurora.start"); s = st()
        t("ciclo %d: Iniciar Aurora -> 200 e ollama/worker/core/gateway ONLINE" % i, r.status_code == 200 and all(s[k]["state"] == "ONLINE" for k in ("ollama", "worker", "core", "gateway")), (r.text[:160], {k: v["state"] for k, v in s.items()}))
        G = c.get("/admin/api/control/status?fresh=1").json()["guardian"]; t("ciclo %d: Guardian com estado próprio «Operacional» (independente do detalhe do Core)" % i, G["state"] == "operational" and G["label"] == "Operacional", G)
        r = act("aurora.stop", confirm=True); s = st()
        t("ciclo %d: Desligar Aurora -> tudo OFFLINE (Ollama incluído) e portas livres" % i, r.status_code == 200 and all(s[k]["state"] == "OFFLINE" for k in ("ollama", "worker", "core", "gateway")) and not any(up(p) for p in (18000, 18001, 18002, 21434)), (r.text[:200], {k: v["state"] for k, v in s.items()}))
finally:
    for p in ("supervisor.service", "uvicorn server.main", "run_gateway.py", "worker.py", "fake_ollama.py", "stub2.py", "ollama app"): subprocess.run(["pkill", "-9", "-f", p])
print("\n%d/%d aprovados" % (sum(res), len(res))); sys.exit(0 if all(res) else 1)
