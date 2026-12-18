"""Aurora control module (Windows). One entry for the whole stack: core(8000) + worker(8002) + gateway(8001).
install|start|stop|status|test|rollback|keys|bench. Idempotent; reports never contain secrets."""
import getpass, json, os, secrets, subprocess, sys, tempfile, time
from pathlib import Path
import psutil

HERE = Path(__file__).resolve().parent
AU = HERE.parent
PY = Path(os.environ.get("AUA_PYTHON") or AU / ".venv" / "Scripts" / "python.exe")
if not PY.exists(): PY = Path(sys.executable)
VPY = Path(os.environ.get("AUA_VISION_PYTHON") or AU / ".venv-vision" / "Scripts" / "python.exe")
DATA, LOGS, REP = HERE / "data", HERE / "logs", HERE / "reports"
STATE = DATA / "state.json"
PORTS = {}
if sys.argv[1:2] == ["test"]:
    DATA = Path(os.environ.get("AUA_DATA") or DATA)
    LOGS = Path(os.environ.get("AUA_LOGS") or DATA.parent / "logs")
    REP = DATA.parent / "reports"
    try:
        PORTS = json.loads((DATA / "supervisor.json").read_text(encoding="utf-8-sig")).get("ports", {}) or {}
    except (OSError, ValueError, AttributeError):
        pass
GW_PORT, CORE_PORT, OLLAMA_PORT, WK_PORT = (int(PORTS.get(name, default)) for name, default in
                                           (("gateway", 8001), ("core", 8000), ("ollama", 11434), ("worker", 8002)))
LOOP = ("127.0.0.1", "::1")
sys.path.insert(0, str(HERE))
os.environ.setdefault("AUA_DATA", str(DATA)); os.environ.setdefault("AUA_LOGS", str(LOGS))
FLAGS = set(a for a in sys.argv[2:] if a.startswith("--"))
ARGS = [a for a in sys.argv[2:] if not a.startswith("--")]


def now(): return time.strftime("%Y-%m-%d %H:%M:%S")
def load():
    try: return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError): return {}
def save(d): DATA.mkdir(parents=True, exist_ok=True); STATE.write_text(json.dumps(d, indent=2), encoding="utf-8")
def report(name, obj, md=None):
    REP.mkdir(parents=True, exist_ok=True); (REP / (name + ".json")).write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8")
    if md: (REP / (name + ".md")).write_text(md, encoding="utf-8")


def listeners(port):
    out = []
    for c in psutil.net_connections(kind="tcp"):
        if c.status == "LISTEN" and c.laddr.port == port:
            try: p = psutil.Process(c.pid) if c.pid else None
            except psutil.Error: p = None
            out.append({"addr": c.laddr.ip, "pid": c.pid, "cmdline": " ".join(p.cmdline())[:300] if p else None})
    return out


def core_key():
    k = os.environ.get("AURORA_API_KEY") or os.environ.get("AUA_CORE_KEY")
    if k: return k
    if not sys.stdin or not sys.stdin.isatty(): sys.exit("AURORA_API_KEY não definida e não há terminal interativo (o AURORA.ps1 oficial define-a via Ensure-CoreKey).")
    return getpass.getpass("AURORA_API_KEY do núcleo (não é gravada): ")


def http(method, path, key=None, body=None, port=GW_PORT, timeout=130, headers=None, **kw):
    import httpx
    if key is not None and not isinstance(key, str): raise TypeError("http(): 'key' tem de ser str; passe o corpo JSON como body=... (recebido %s)" % type(key).__name__)
    h = {"Authorization": "Bearer " + key} if key else {}
    h.update(headers or {})
    return httpx.request(method, "http://127.0.0.1:%d%s" % (port, path), json=body, headers=h, timeout=timeout, **kw)


def core_info(ckey=None):
    try:
        if not ckey: return http("GET", "/health", port=CORE_PORT, timeout=4).json()
        return http("GET", "/v1/guardian/status", ckey, port=CORE_PORT, timeout=4).json()
    except Exception: return None


def alive(rec):
    try:
        p = psutil.Process(rec["pid"]); return abs(p.create_time() - rec["create_time"]) < 2
    except (psutil.Error, KeyError, TypeError): return False


def kill(rec, marker):
    try:
        p = psutil.Process(rec["pid"])
        if abs(p.create_time() - rec["create_time"]) < 2 and marker in " ".join(p.cmdline()):
            p.terminate()
            try: p.wait(10)
            except psutil.TimeoutExpired: p.kill()
            return True
    except psutil.Error: pass
    return False


def spawn(py, script, env, logname):
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    p = subprocess.Popen([str(py), "-B", str(script)], cwd=str(HERE), env=env, creationflags=flags, stdout=open(LOGS / logname, "ab"), stderr=subprocess.STDOUT)
    return {"pid": p.pid, "create_time": psutil.Process(p.pid).create_time(), "started": now()}


def wait_listen(port, secs=20):
    for _ in range(int(secs * 2)):
        time.sleep(0.5)
        if listeners(port): return True
    return False


# ------------------------------------------------------------------ install
def cmd_install():
    r = {"ts": now(), "python": str(PY), "vision_python": str(VPY), "checks": {}}
    for m in ("fastapi", "uvicorn", "httpx", "psutil"):
        try: __import__(m); r["checks"][m] = "ok"
        except ImportError: r["checks"][m] = "MISSING"
    r["checks"]["vision_python"] = "ok" if VPY.exists() else "MISSING"
    if VPY.exists():
        p = subprocess.run([str(VPY), "-I", "-c", "import PIL, pypdfium2; print('ok')"], capture_output=True, text=True)
        r["checks"]["vision_env_PIL_pypdfium2"] = "ok" if p.stdout.strip() == "ok" else "MISSING: " + (p.stderr.strip()[-120:])
    DATA.mkdir(parents=True, exist_ok=True); LOGS.mkdir(parents=True, exist_ok=True)
    r["core_listener_8000"] = listeners(CORE_PORT); r["ollama_listener_11434"] = listeners(OLLAMA_PORT)
    r["old_gateway_listener_8001"] = listeners(GW_PORT); r["worker_listener_8002"] = listeners(WK_PORT)
    gi = core_info()
    r["core_health"] = gi
    r["core_patch_files_present"] = "run_inference" in (AU / "server" / "main.py").read_text(encoding="utf-8", errors="ignore") if (AU / "server" / "main.py").exists() else False
    r["engines_built"] = {k: (AU / "engines" / k / "bin" / "Release" / "net10.0" / (k + ".exe")).exists() for k in ("dwg", "ifc")}
    r["tesseract"] = bool(subprocess.run(["where", "tesseract"], capture_output=True, shell=True).returncode == 0) or (Path(os.environ.get("ProgramFiles", "")) / "Tesseract-OCR" / "tesseract.exe").exists()
    r["backups_present"] = sorted(p.name for p in (AU / "backups").glob("*")) if (AU / "backups").exists() else []
    r["ok"] = all(v == "ok" for v in r["checks"].values()) and bool(r["core_listener_8000"])
    st = load(); st["install"] = {"ts": r["ts"], "core_cmdline": [x["cmdline"] for x in r["core_listener_8000"]], "core_cwd": None}
    for x in r["core_listener_8000"]:
        try: st["install"]["core_cwd"] = psutil.Process(x["pid"]).cwd()
        except psutil.Error: pass
    save(st); report("install_report", r); print(json.dumps(r, indent=2))
    if not r["core_patch_files_present"]: print("\nAVISO: ficheiros do núcleo sem as correções da fase 2.")
    return 0 if r["ok"] else 1


# ------------------------------------------------------------------ start / stop
def cmd_start():
    st = load(); ckey = core_key()
    ci = core_info(ckey)
    if not ci: print("Núcleo Aurora não responde em 8000 (ou chave errada)."); return 1
    if "scheduler" not in ci:
        print("O núcleo em execução ainda NÃO tem as correções (fila justa/cancelamento/embeddings).")
        if "--restart-core" in FLAGS: 
            if not restart_core(st, ckey): return 1
        else: print("O gateway arranca em modo compatível; para ativar as correções reinicie o núcleo: START_AURORA_UNIFIED.ps1 --restart-core")
    if (st.get("gateway") and alive(st["gateway"])) or (st.get("worker") and alive(st["worker"])):
        print("Já em execução (use STOP primeiro)."); return 0
    for port in (GW_PORT, WK_PORT):
        if listeners(port): print("Porta %d ocupada por: %s\nPare o processo antigo primeiro (gateway antigo: STOP_AURORA_TEST_API.ps1)." % (port, listeners(port))); return 1
    if not VPY.exists(): print("Ambiente .venv-vision não encontrado:", VPY); return 1
    wtok = secrets.token_urlsafe(32)
    base = {k: v for k, v in os.environ.items() if k not in ("AURORA_API_KEY", "AUA_CORE_KEY")}   # worker never sees the core key
    base.update(PYTHONDONTWRITEBYTECODE="1", AUA_DATA=str(DATA), AUA_LOGS=str(LOGS), AUA_WORKER_TOKEN=wtok)
    st["worker"] = spawn(VPY, HERE / "worker.py", base, "worker.out")
    if not wait_listen(WK_PORT): kill(st["worker"], "worker.py"); print("Worker não arrancou (ver logs\\worker.out)."); return 1
    st["gateway"] = spawn(PY, HERE / "run_gateway.py", dict(base, AUA_CORE_KEY=ckey), "gateway.out")
    if not wait_listen(GW_PORT) or any(x["addr"] not in LOOP for x in listeners(GW_PORT) + listeners(WK_PORT)):
        kill(st["gateway"], "run_gateway.py"); kill(st["worker"], "worker.py"); print("Arranque falhou ou escuta fora de loopback; abortado."); return 1
    save(st)
    print("Aurora Unified ativa: gateway 127.0.0.1:8001, worker 127.0.0.1:8002 (pids %d/%d). Cloudflare Tunnel NÃO iniciado." % (st["gateway"]["pid"], st["worker"]["pid"])); return 0


def restart_core(st, ckey, expect_fix=True):
    inst = st.get("install") or {}
    cmds = inst.get("core_cmdline") or []
    ls = listeners(CORE_PORT)
    if not ls or not cmds or not cmds[0]: print("INSTALL não registou como o núcleo foi lançado; reinicie-o manualmente."); return False
    pid = ls[0]["pid"]; p = psutil.Process(pid); cmd = p.cmdline(); cwd = p.cwd()
    try: old_env = p.environ()
    except Exception: old_env = None
    if not old_env: print("Não consegui ler o ambiente do processo do núcleo; não o reinicio (reinicie manualmente)."); return False
    if "server.main" not in " ".join(cmd): print("Processo em 8000 não parece o núcleo (server.main); não toco nele."); return False
    print("A reiniciar o núcleo (pid %d) com o mesmo comando; qualquer pedido em curso é interrompido." % pid)
    p.terminate()
    try: p.wait(15)
    except psutil.TimeoutExpired: p.kill()
    env = dict(old_env, AURORA_API_KEY=ckey)   # original environment of the core process, preserved
    flags = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.Popen(cmd, cwd=cwd, env=env, creationflags=flags, stdout=open(LOGS / "core.out", "ab"), stderr=subprocess.STDOUT)
    if not wait_listen(CORE_PORT, 40): print("Núcleo não voltou a escutar em 8000. Arranque-o manualmente com:", " ".join(cmd)); return False
    time.sleep(2); ci = core_info(ckey)
    ok = bool(ci) if not expect_fix else bool(ci and "scheduler" in ci)
    print("Núcleo reiniciado." + (" Correções ativas." if expect_fix else "") if ok else "Núcleo voltou mas sem correções (ver logs\\core.out)."); return ok


def cmd_stop():
    st = load(); did = []
    for k, marker in (("gateway", "run_gateway.py"), ("worker", "worker.py")):
        if st.get(k):
            if kill(st[k], marker): did.append(k)
            elif alive(st[k]): print("PID de %s reutilizado por outro processo; não terminado." % k)
            st.pop(k, None)
    save(st); left = listeners(GW_PORT) + listeners(WK_PORT)
    print("Parado:", ", ".join(did) or "nada registado", "| portas 8001/8002 livres." if not left else "| AVISO ainda ocupadas: %s" % left); return 0


def cleanup_stale_tmpkeys():
    """Keys left active by an interrupted run (label starts with 'selftest') are revoked. Real keys are never touched."""
    import keystore
    n = 0
    for e in keystore.list_keys():
        if e.get("status") == "active" and str(e.get("label", "")).startswith("selftest"): n += keystore.revoke(e["id"])
    return n


def _tmpkey(scopes=("chat", "calc", "embeddings", "orchestrate", "files", "documents", "vision", "plans", "memory"), rate=1000, **kw):
    import keystore
    return keystore.create(kw.pop("label", "selftest"), scopes, rate, **kw)


def cmd_status():
    import keystore
    ckey = os.environ.get("AURORA_API_KEY")
    r = {"ts": now(), "state": {k: load().get(k) for k in ("gateway", "worker")}, "listeners": {str(p): listeners(p) for p in (GW_PORT, WK_PORT, CORE_PORT, OLLAMA_PORT)}}
    r["all_listeners_loopback"] = all(x["addr"] in LOOP for v in r["listeners"].values() for x in v)
    r["cloudflared_running"] = any("cloudflared" in (p.info["name"] or "").lower() for p in psutil.process_iter(["name"]))
    r["core"] = core_info(ckey) if ckey else core_info()
    r["keys"] = keystore.list_keys()
    if r["listeners"][str(GW_PORT)]:
        key, kid = _tmpkey(scopes=("chat",))
        try: r["capabilities"] = http("GET", "/v1/capabilities", key, timeout=15).json()
        finally: keystore.revoke(kid)
    report("status_report", r); print(json.dumps(r, indent=2)); return 0


def cmd_keys():
    import keystore
    a = ARGS
    if not a or a[0] == "list": print(json.dumps(keystore.list_keys(), indent=2)); return 0
    opts = dict(x.split("=", 1) for x in a[1:] if "=" in x); pos = [x for x in a[1:] if "=" not in x]
    lim = {k: int(opts[k]) for k in ("rate_steps", "max_steps", "max_conc") if k in opts}
    if opts.get("delegate_tenants") in ("1", "true", "yes"): lim["delegate_tenants"] = True
    if a[0] == "create":
        scopes = (pos[0].split(",") if pos else ["chat", "calc", "embeddings", "orchestrate"])
        key, kid = keystore.create("construpilot" if "label" not in opts else opts["label"], scopes, int(opts.get("rate", 10)), **lim)
        print("Chave (mostrada UMA vez):", key, "\nid:", kid, "\nscopes:", scopes); return 0
    if a[0] == "update":
        ok = keystore.update(pos[0], **({"scopes": opts["scopes"].split(",")} if "scopes" in opts else {}), **({"rate_chat": int(opts["rate"])} if "rate" in opts else {}), **lim)
        print("atualizada" if ok else "chave ativa não encontrada"); return 0 if ok else 1
    if a[0] == "revoke": print("revogadas:", keystore.revoke(pos[0] if pos[0] != "all" else None, pos[0] == "all")); return 0
    if a[0] == "rotate": key, kid = keystore.rotate(int(pos[0]) * 60 if pos else 0, **lim); print("Nova chave:", key, "\nid:", kid); return 0
    print("Uso: keys create [scopes] [rate=N] [max_conc=N] [max_steps=N] [rate_steps=N] [label=X] | update <id> [scopes=a,b] [rate=N]... | list | revoke <id|all> | rotate [min]"); return 1


# ------------------------------------------------------------------ real tests
def cmd_test():
    import base64, keystore, registry, threading
    ckey = core_key(); results = []
    def t(n, ok, info=""): results.append({"test": n, "ok": bool(ok), "info": str(info)[:220]}); print(("PASS " if ok else "FAIL ") + n, str(info)[:120])
    ok_of = lambda n: any(x["test"] == n and x["ok"] for x in results)
    if not (listeners(GW_PORT) and listeners(WK_PORT)): print("Gateway/worker não estão a correr (START primeiro)."); return 1
    stale = cleanup_stale_tmpkeys()
    if stale: print("Revogadas %d chaves temporárias de uma execução interrompida." % stale)
    started = now()
    # a previous report must never look current: replace it immediately with a RUNNING marker
    report("test_report", {"state": "running", "started": started, "all_passed": False, "results": []}, "# Aurora Unified — testes reais\n\nESTADO: EM EXECUÇÃO desde %s (relatório anterior removido). Se esta mensagem persistir, a execução foi interrompida.\n" % started)
    fx = Path(tempfile.mkdtemp(prefix="aua_fx_"))
    kid = kid3 = kidb = None; state = "complete"; created_files = []
    try:
        subprocess.run([str(VPY), "-I", "-B", str(HERE / "tests" / "make_fixtures.py"), str(fx)], check=True, capture_output=True, timeout=30)
        key, kid = _tmpkey(max_conc=4, max_steps=30, delegate_tenants=True); k3, kid3 = _tmpkey(scopes=("chat",), rate=3); kb, kidb = _tmpkey(scopes=("chat", "calc"), rate=1000)
        H = lambda k=None, **x: {"Authorization": "Bearer " + (k or key), **x}
        f64 = lambda n: base64.b64encode((fx / n).read_bytes()).decode()
        m = lambda c="Responde apenas: OK", mod="aurora-fast": {"model": mod, "max_tokens": 40, "messages": [{"role": "user", "content": c}]}
        # ---- exposure & security
        ls = listeners(GW_PORT) + listeners(WK_PORT); t("gateway/worker só em loopback", all(x["addr"] in LOOP for x in ls), ls)
        t("núcleo (8000) só em loopback", all(x["addr"] in LOOP for x in listeners(CORE_PORT)), listeners(CORE_PORT))
        t("ollama só em loopback", all(x["addr"] in LOOP for x in listeners(OLLAMA_PORT)), listeners(OLLAMA_PORT))
        t("401 sem chave / inválida", http("GET", "/v1/models").status_code == 401 and http("GET", "/v1/models", "cpk_invalida").status_code == 401)
        t("GET /v1/models 200 com chave válida", http("GET", "/v1/models", key).status_code == 200)
        for p in ("/admin", "/admin/api/session", "/admin/api/control/status", "/v1/system", "/v1/engines", "/v1/core/ask", "/v1/guardian/status", "/v1/scheduler/lease", "/docs"):
            t("bloqueado " + p, http("GET", p, key).status_code == 404)
        t("worker exige token", http("POST", "/run", body={"op": "status"}, port=WK_PORT).status_code == 401)
        # ---- core fixes (real core, real Ollama)
        ci = core_info(ckey); t("núcleo com Guardian justo (fila+cancelamento)", bool(ci and "scheduler" in ci and ci.get("cancel_on_disconnect")), (ci or {}).get("version"))
        if ci and "scheduler" in ci:
            r = http("POST", "/v1/core/ask", ckey, {"question": "Qual é o volume de uma laje de 10 m2 com 20 cm?"}, port=CORE_PORT, timeout=190)
            t("/v1/core/ask sem auto-chamada (200)", r.status_code == 200 and bool(r.json().get("answer")), r.status_code)
            import httpx
            try: http("POST", "/v1/chat/completions", ckey, m("Escreve um texto muito longo sobre betão.", "aurora-pro") | {"max_tokens": 1024}, port=CORE_PORT, timeout=1.5)
            except httpx.TimeoutException: pass
            freed = False
            for _ in range(15):
                time.sleep(1)
                if (core_info(ckey) or {}).get("active", 1) == 0: freed = True; break
            t("desligar cliente liberta a vaga do Guardian (≤15 s)", freed, (core_info(ckey) or {}).get("counters"))
            out = {}
            def gw(): out["g"] = http("POST", "/v1/chat/completions", key, m(), timeout=190).status_code
            def pers(): out["p"] = http("POST", "/v1/chat/completions", ckey, m(), port=CORE_PORT, timeout=190, headers={"X-Aurora-Principal": "personal"}).status_code
            th = [threading.Thread(target=gw), threading.Thread(target=pers)]; [x.start() for x in th]; [x.join(timeout=195) for x in th]
            t("uso pessoal + gateway em simultâneo: ambos servidos pela fila central", out == {"g": 200, "p": 200}, out)
        # ---- compat endpoints (real model)
        for mod in ("aurora-fast", "aurora-pro"):
            r = http("POST", "/v1/chat/completions", key, m(mod=mod), timeout=190); t("chat real " + mod, r.status_code == 200 and bool(r.json()["choices"][0]["message"]["content"]), r.status_code)
        t("trace headers", "x-aurora-core-request-id" in http("POST", "/v1/chat/completions", key, m(), timeout=190).headers)
        r = http("POST", "/v1/responses", key, {"model": "aurora-fast", "input": "Responde apenas: OK", "max_output_tokens": 40}, timeout=190); t("responses real", r.status_code == 200 and r.json()["status"] in ("completed", "incomplete"), r.status_code)
        r = http("POST", "/v1/messages", key, {"model": "aurora-fast", "max_tokens": 40, "messages": [{"role": "user", "content": "Responde apenas: OK"}]}, timeout=190); t("messages real", r.status_code == 200 and r.json()["type"] == "message", r.status_code)
        r = http("POST", "/v1/embeddings", key, {"model": "aurora-embed-m3", "input": ["betão armado", "laje maciça"]}, timeout=190)
        t("embeddings real (bge-m3, 1024)", r.status_code == 200 and len(r.json()["data"][0]["embedding"]) == 1024, r.status_code)
        c = http("POST", "/v1/calculations", key, {"operation": "concrete_volume", "inputs": {"area_m2": 240, "thickness_cm": 18, "extra_percent": 7}}).json()
        d = http("POST", "/v1/compute/concrete-volume", ckey, {"area_m2": 240, "thickness_cm": 18, "extra_percent": 7}, port=CORE_PORT).json()
        t("paridade cálculo gateway==núcleo", c.get("result") == d, c.get("result", {}).get("total_volume_m3"))
        t("stream=true → 400", http("POST", "/v1/chat/completions", key, {**m(), "stream": True}).status_code == 400)
        # ---- engines through the gateway (real)
        u = http("POST", "/v1/files", key, files={"file": ("native.pdf", (fx / "native.pdf").read_bytes(), "application/pdf")}, data={"purpose": "user_data"}); fid = u.json().get("id"); created_files.append(fid)
        t("files upload/list", u.status_code == 200 and fid in [x["id"] for x in http("GET", "/v1/files", key).json()["data"]])
        r = http("POST", "/v1/documents/analyze", key, {"files": [{"file_id": fid}], "input": "What is the slab thickness?"}, timeout=190).json()
        t("PDF nativo: evidência verificada + resposta", r.get("status") == "completed" and "18" in json.dumps(r.get("evidence")) and r["validation"]["numbers_grounded_in_evidence"], r.get("answer"))
        r = http("POST", "/v1/documents/analyze", key, {"files": [{"data_base64": f64("scan.pdf"), "filename": "scan.pdf"}], "input": "total volume"}, timeout=190).json()
        t("PDF digitalizado → OCR real → evidência", "46.224" in json.dumps(r.get("evidence", [])), r.get("answer"))
        r = http("POST", "/v1/documents/analyze", key, {"files": [{"file_id": fid}], "options": {"extract": ["area_m2", "thickness_cm", "architect"]}}, timeout=190).json()
        ex = r.get("extraction", {}); t("extração estruturada com verificação de origem", ex.get("thickness_cm", {}).get("grounded") is True and ex.get("architect", {}).get("grounded") is False, ex)
        r = http("POST", "/v1/images/analyze", key, {"files": [{"data_base64": f64("ocr.png"), "filename": "ocr.png"}], "input": "Qual o texto escrito na imagem?"}, timeout=240); d = r.json()
        t("visão real (qwen3-vl) lê '46.224'", "46.224" in json.dumps(d.get("vision", {})) , d.get("vision"))
        t("OCR real lê '46.224'", "46.224" in (d.get("ocr") or {}).get("text", ""), (d.get("ocr") or {}).get("text"))
        st = core_info(ckey) or {}; t("lease de visão libertado", st.get("active", 1) == 0 and st.get("scheduler", {}).get("leases", 1) == 0, st.get("scheduler"))
        d = http("POST", "/v1/aurora/run", key, {"input": "Preciso do volume de betão de uma laje de 240 m2 com espessura 18 cm e 7% de desperdício"}, timeout=240).json()
        t("orquestração betão: 46.224 determinístico e fundamentado", d.get("status") == "completed" and d["result"]["total_volume_m3"] == "46.224", d.get("answer"))
        d = http("POST", "/v1/aurora/run", key, {"input": "Calcula o volume de betão desta laje", "files": [{"data_base64": f64("slab.pdf"), "filename": "slab.pdf"}]}, timeout=300).json()
        t("multi-motor PDF→extração→cálculo", d.get("status") == "completed" and d["result"]["total_volume_m3"] == "46.224" and len(d["engines_used"]) >= 3, d.get("plan"))
        d = http("POST", "/v1/aurora/run", key, {"input": "soma de volume onde element = slab", "files": [{"data_base64": f64("t.csv"), "filename": "t.csv"}]}, timeout=240).json()
        t("tabela exata 266/5", d.get("status") == "completed" and d["result"]["value"] == "266/5", d.get("answer"))
        d = http("POST", "/v1/aurora/run", key, {"input": "Calcula a derivada em x=1 com nós 0,1,2 e valores 0,1,4"}, timeout=240).json()
        t("ciência exata derivada = 2", d.get("status") == "completed" and d["result"]["value"] == "2", d.get("answer"))
        http("POST", "/v1/aurora/memory", key, {"action": "put", "name": "obra1", "text": "A obra da Rua X usa betão C25/30 na fundação"})
        t("memória isolada por tenant", http("POST", "/v1/aurora/memory", key, {"action": "search", "query": "betão fundação"}).json().get("status") == "evidence"
          and http("POST", "/v1/aurora/memory", key, {"action": "search", "query": "betão fundação"}, headers={"X-Aurora-Tenant": "u2"}).json().get("status") == "abstained")
        for kind, f in (("ifc", AU / "engines" / "ifc" / "aurora_test.ifc"),):
            if f.exists():
                d = http("POST", "/v1/aurora/run", key, {"input": "inventário", "files": [{"data_base64": base64.b64encode(f.read_bytes()).decode(), "filename": "aurora_test.ifc"}]}, timeout=240).json()
                inv = (d.get("result") or {}); t("IFC: inventário real, sem autorização de medição", inv.get("measurement_authorized") is False and d.get("status") == "experimental", {k: inv.get(k) for k in ("measurement_authorized", "production_ready")})
        tid = http("POST", "/v1/tasks", key, {"type": "orchestrate", "input": {"input": "volume de betão laje 240 m2 espessura 18 cm 7%"}}).json()["id"]
        for _ in range(120):
            s = http("GET", "/v1/tasks/" + tid, key).json()
            if s["status"] in ("completed", "failed"): break
            time.sleep(1)
        t("tarefa assíncrona completa", s["status"] == "completed" and s["progress"] == 1.0, s["status"])
        ka, kida = _tmpkey(label="selftest-mesmo-label"); kb2, kidb2 = _tmpkey(label="selftest-mesmo-label")   # mesmo label: isolamento é por id da chave
        try:
            fa = http("POST", "/v1/files", ka, files={"file": ("a.csv", b"x,y\n1,2\n", "text/csv")}, data={"purpose": "user_data"}).json().get("id")
            t("chaves com o mesmo label não partilham ficheiros", bool(fa) and http("GET", "/v1/files/" + str(fa), kb2).status_code == 404 and http("GET", "/v1/files/" + str(fa), ka).status_code == 200)
        finally: keystore.revoke(kida); keystore.revoke(kidb2)
        t("tenant sem delegação → 400", http("GET", "/v1/files", k3, headers={"X-Aurora-Tenant": "u1"}).status_code in (400, 403))
        t("isolamento de tarefa (outro tenant)", http("GET", "/v1/tasks/" + tid, key, headers={"X-Aurora-Tenant": "x"}).status_code == 404)
        tid = http("POST", "/v1/tasks", key, {"type": "chat", "input": {"model": "aurora-pro", "max_tokens": 1024, "messages": [{"role": "user", "content": "Escreve um texto muito longo sobre betão."}]}}).json()["id"]; time.sleep(2)
        t("cancelar tarefa", http("DELETE", "/v1/tasks/" + tid, key).json()["status"] == "cancelled")
        freed = False
        for _ in range(15):
            time.sleep(1)
            if (core_info(ckey) or {}).get("active", 1) == 0: freed = True; break
        t("cancelamento liberta o Guardian", freed)
        # ---- limits
        r1 = http("POST", "/v1/chat/completions", k3, m(), timeout=190); turn = r1.headers.get("x-aurora-turn")
        codes = [http("GET", "/v1/models", k3).status_code for _ in range(3)] + [http("POST", "/v1/chat/completions", k3, m(), timeout=190).status_code for _ in range(3)]
        t("rate limit por chave → 429", 429 in codes, codes)
        t("turno de ferramentas: passos internos não consomem o limite independente", bool(turn) and http("POST", "/v1/chat/completions", k3, m(), timeout=190, headers={"X-Aurora-Turn": turn}).status_code == 200)
        log = (LOGS / "gateway.log").read_text(encoding="utf-8", errors="ignore") if (LOGS / "gateway.log").exists() else ""
        t("log sem chaves nem ids de ficheiro", "cpk_" not in log and ckey not in log and "file-" not in log)
        proven = {"chat.completions": ("chat real aurora-fast", "chat real aurora-pro"), "responses": ("responses real",), "messages": ("messages real",), "models.list": ("401 sem chave / inválida", "GET /v1/models 200 com chave válida"),
                  "embeddings": ("embeddings real (bge-m3, 1024)",), "calculations.concrete_volume": ("paridade cálculo gateway==núcleo",), "files": ("files upload/list",),
                  "documents.pdf": ("PDF nativo: evidência verificada + resposta", "PDF digitalizado → OCR real → evidência"), "ocr": ("OCR real lê '46.224'",), "vision": ("visão real (qwen3-vl) lê '46.224'",),
                  "extraction.structured": ("extração estruturada com verificação de origem",), "calculations.table": ("tabela exata 266/5",), "calculations.science": ("ciência exata derivada = 2",),
                  "orchestration.multi_engine": ("multi-motor PDF→extração→cálculo", "orquestração betão: 46.224 determinístico e fundamentado"), "memory.isolated": ("memória isolada por tenant",),
                  "evidence.search": ("PDF nativo: evidência verificada + resposta",), "plans.ifc_inventory": ("IFC: inventário real, sem autorização de medição",), "tools.function_calling": ()}
        for cap, need in proven.items():
            if need and all(ok_of(n) for n in need): registry.record(cap, {"tests": list(need), "environment": "windows-real"}, True)
    except KeyboardInterrupt:
        state = "aborted"; t("EXECUÇÃO INTERROMPIDA (Ctrl+C)", False, "")
    except Exception as e:
        state = "aborted"; t("ERRO NÃO TRATADO no script de testes", False, "%s: %s" % (type(e).__name__, str(e)[:160]))
    finally:
        for i in (kid, kid3, kidb):
            if i: keystore.revoke(i)
        for f in created_files:
            try: http("DELETE", "/v1/files/" + f, key=key)
            except Exception: pass
        left = cleanup_stale_tmpkeys()
        if left: print("AVISO: restavam %d chaves temporárias; revogadas." % left)
    ok = state == "complete" and all(x["ok"] for x in results)
    md = "# Aurora Unified — testes reais (%s)\n\nESTADO: %s (início %s)\n\n" % (now(), state.upper(), started) + "\n".join("- %s %s %s" % ("PASS" if x["ok"] else "FAIL", x["test"], x["info"]) for x in results)
    report("test_report", {"state": state, "started": started, "ts": now(), "all_passed": ok, "results": results}, md)
    print("\nTOTAL: %d/%d%s" % (sum(x["ok"] for x in results), len(results), "" if state == "complete" else "  (EXECUÇÃO ABORTADA — resultados incompletos)")); return 0 if ok else 1


def cmd_rollback():
    import keystore
    if "--confirm-revoke-all-keys" not in FLAGS:
        print("O 'rollback' da Unified REVOGA TODAS AS CHAVES e arquiva o ledger. Não é o rollback oficial (use C:\\AuroraAPI\\AURORA.ps1 rollback -Yes). Para o executar mesmo: rollback --confirm-revoke-all-keys"); return 2
    cmd_stop(); n = keystore.revoke(all_keys=True)
    lg = DATA / "validation_ledger.json"
    if lg.exists(): lg.rename(DATA / ("validation_ledger.%d.bak" % time.time()))
    print("Rollback: gateway e worker parados, %d chaves revogadas, ledger arquivado. O núcleo mantém as correções da fase 2 (para as repor ao estado original: AURORA.ps1 restore-core). Modelos e backups intocados." % n); return 0


def cmd_restore_core():
    """Put back the three original core files from backups\\core-fix-20261202. Does not stop or start anything."""
    import shutil
    bk = AU / "backups" / "core-fix-20261202"; names = ("main.py", "v888_guardian.py", "core_lab.py")
    if not all((bk / n).exists() for n in names): print("Backup em falta:", bk); return 1
    for n in names: shutil.copy2(bk / n, AU / "server" / n)
    print("Ficheiros do núcleo repostos a partir de", bk, "- NÃO reiniciei nada. O núcleo só muda no próximo reinício coordenado: C:\\AuroraAPI\\AURORA.ps1 restart -Yes -AdoptCore"); return 0


def cmd_bench():
    key, kid = _tmpkey(rate=100000, max_conc=4, max_steps=100)
    import keystore
    try:
        a = ["--arm", "unified=http://127.0.0.1:8001|" + key] + ARGS
        return subprocess.call([str(PY), "-B", str(HERE / "bench" / "run_bench.py")] + a)
    finally: keystore.revoke(kid)


if __name__ == "__main__":
    if sys.argv[1] == "admin":                   # administrative password: status | reset (local recovery)
        import admin_auth; sys.exit(admin_auth.main(sys.argv[2:]))
    if sys.argv[1] in ("release", "dev"):          # STABLE/DEVELOPMENT management (channels.py)
        import channels; sys.exit(channels.main(sys.argv[1:]))
    cmds = {"install": cmd_install, "start": cmd_start, "stop": cmd_stop, "status": cmd_status, "test": cmd_test, "rollback": cmd_rollback, "restore-core": cmd_restore_core, "keys": cmd_keys, "bench": cmd_bench}
    sys.exit(cmds[sys.argv[1]]())
