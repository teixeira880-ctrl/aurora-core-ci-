"""STABLE / DEVELOPMENT management for the same Aurora (no second platform).
STABLE  = the live tree (C:\\AuroraAPI), what clients use. Changed ONLY by `release activate` (approved, regression-tested, backed up, reversible).
DEVELOPMENT = a git worktree on branch `develop` in <live>/dev with its own data, keys, ports (8100/8101/8102), low priority, and
              it yields to production traffic. Same code base, same git repository, different channel.
CLI (through the official control entry):  control.py release status|init|history|contract|regression|approve|promote|activate|rollback|backups
                                           control.py dev start|stop|status|checkpoint|checkpoints|restore"""
import hashlib, json, os, secrets, shutil, subprocess, sys, tarfile, time, urllib.request, urllib.error
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = Path(os.environ.get("AUA_LIVE_ROOT") or HERE.parent).resolve()          # live tree = STABLE
DEV = ROOT / "dev"
REL = ROOT / "releases"
HIST = REL / "history.jsonl"
CONTRACT = REL / "api_contract.json"
DEV_PORTS = {"core": 8100, "gateway": 8101, "worker": 8102}
STABLE_PORTS = {"core": 8000, "gateway": 8001, "worker": 8002}
SECRET_PATTERNS = ("keys.json", ".env", ".key", ".pem")


class ChannelError(Exception): pass


def _now(): return time.strftime("%Y-%m-%d %H:%M:%S")
def _ts(): return time.strftime("%Y%m%d-%H%M%S")


def git(*a, cwd=None, check=True):
    try: p = subprocess.run(["git", *a], cwd=str(cwd or ROOT), capture_output=True, text=True, timeout=120)
    except FileNotFoundError: raise ChannelError("git não está instalado")
    if check and p.returncode != 0: raise ChannelError("git %s falhou: %s" % (" ".join(a[:3]), (p.stderr or p.stdout).strip()[:300]))
    return p.stdout.strip()


def have_repo(path=ROOT): return (Path(path) / ".git").exists()
def version(path=ROOT):
    try: return (Path(path) / "VERSION").read_text(encoding="utf-8").strip()
    except OSError: return "?"


def log_event(action, ok=True, **kw):
    REL.mkdir(parents=True, exist_ok=True)
    with open(HIST, "a", encoding="utf-8") as f: f.write(json.dumps({"t": int(time.time()), "when": _now(), "action": action, "ok": ok, **kw}, ensure_ascii=False) + "\n")


def history(limit=100):
    try: rows = [json.loads(l) for l in HIST.read_text(encoding="utf-8").splitlines() if l.strip()]
    except OSError: return []
    return rows[-limit:][::-1]


def _read(p, default):
    try: return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError): return default


def _write(p, obj):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True); tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8"); os.replace(tmp, p)


def _alive(port):
    import socket
    try:
        with socket.create_connection(("127.0.0.1", port), 0.6): return True
    except OSError: return False


def live_branch(): return git("rev-parse", "--abbrev-ref", "HEAD")
def tags(pattern): return [t for t in git("tag", "-l", pattern, "--sort=-creatordate").splitlines() if t]
def head(path=ROOT): return git("rev-parse", "HEAD", cwd=path)
def dirty(path=ROOT, tracked_only=False): return [l for l in git("status", "--porcelain", *(["-uno"] if tracked_only else []), cwd=path).splitlines() if l.strip()]


# ------------------------------------------------------------------ status (dashboard + CLI)
def status():
    st = {"live_root": str(ROOT), "git": have_repo(), "stable": {"version": version(), "ports": STABLE_PORTS, "up": {k: _alive(v) for k, v in STABLE_PORTS.items()}},
          "development": {"exists": DEV.exists(), "ports": DEV_PORTS, "up": {k: _alive(v) for k, v in DEV_PORTS.items()}}, "history": history(30)}
    if not st["git"]: st["note"] = "Sem repositório Git em %s: executar primeiro ops\\INIT_GIT_OFFICIAL.ps1 e depois `release init`." % ROOT; return st
    try:
        t = tags("stable-*"); at = git("tag", "--points-at", "HEAD", "-l", "stable-*", check=False).split()
        st["stable"].update(commit=head()[:12], branch=live_branch(), tag=at[-1] if at else None, tags=t[:10], drift=dirty(tracked_only=True)[:20])
        if DEV.exists() and have_repo(DEV):
            h = head(DEV); reg = _read(REL / "regression" / (h + ".json"), None); ap = _read(REL / "approvals.json", {}).get(h)
            st["development"].update(version=version(DEV), branch=git("rev-parse", "--abbrev-ref", "HEAD", cwd=DEV), commit=h[:12], full_commit=h, dirty=dirty(DEV)[:30],
                                     ahead=int(git("rev-list", "--count", "HEAD", "^" + head(), cwd=DEV) or 0),
                                     regression=({"passed": reg["passed"], "when": reg["when"], "failed": [r["test"] for r in reg["results"] if not r["ok"]][:10]} if reg else None),
                                     approval=ap, checkpoints=[x for x in git("tag", "-l", "dev-cp-*", "--sort=-creatordate", cwd=DEV).splitlines()][:15])
        st["pending_activation"] = _read(REL / "pending.json", None)
        st["backups"] = sorted(p.name for p in (REL / "backups").glob("*"))[-5:] if (REL / "backups").exists() else []
    except ChannelError as e: st["error"] = str(e)
    return st


# ------------------------------------------------------------------ init
def init():
    if not have_repo(): raise ChannelError("Sem repositório Git em %s. Executar primeiro ops\\INIT_GIT_OFFICIAL.ps1 (consolidação)." % ROOT)
    if dirty(tracked_only=True): raise ChannelError("A árvore operacional tem alterações por submeter: criar o commit baseline antes de `release init`.")
    REL.mkdir(parents=True, exist_ok=True)
    ex = ROOT / ".git" / "info" / "exclude"; cur = ex.read_text(encoding="utf-8") if ex.exists() else ""
    for line in ("/dev/", "/releases/"):
        if line not in cur: cur += ("\n" if cur and not cur.endswith("\n") else "") + line + "\n"
    ex.write_text(cur, encoding="utf-8")
    if not tags("stable-*"):
        git("tag", "-a", "stable-0001", "-m", "STABLE baseline " + version()); log_event("init-stable", tag="stable-0001", version=version(), commit=head()[:12], by="cli")
    if not DEV.exists():
        if git("branch", "--list", "develop", check=False): git("worktree", "add", str(DEV), "develop")
        else: git("worktree", "add", "-b", "develop", str(DEV))
        log_event("init-dev", commit=head(DEV)[:12], by="cli")
    contract(write=True)
    _write(REL / "approvals.json", _read(REL / "approvals.json", {}))
    return status()


# ------------------------------------------------------------------ API contract (compatibility gate)
def _python(tree):
    cfg = _read(tree / "ops" / "aurora.config.json", {}); cp = cfg.get("control_python")
    cand = (tree / cp) if cp else None
    if cand and cand.exists(): return str(cand)
    live = ROOT / ".venv" / "Scripts" / "python.exe"
    return str(live) if live.exists() else sys.executable


def contract_of(tree):
    """Route table of the gateway in `tree` (imports its app.py in a throw-away data dir)."""
    import tempfile
    code = "import json,app;print(json.dumps({'routes':sorted([m,p,s] for (m,p),s in app.ROUTES.items()),'dyn':sorted([rx.pattern,sorted(me),sc] for rx,me,sc in app.DYN),'models':list(app.translate.MODEL_IDS)}))"
    env = {**os.environ, "AUA_DATA": tempfile.mkdtemp(), "AUA_LOGS": tempfile.mkdtemp(), "AUA_CHANNEL": "stable", "PYTHONDONTWRITEBYTECODE": "1"}
    env.pop("AUA_DEV_ROOT", None)
    p = subprocess.run([_python(tree), "-c", code], cwd=str(tree / "aurora_unified"), env=env, capture_output=True, text=True, timeout=90)
    if p.returncode != 0: raise ChannelError("não foi possível ler as rotas de %s: %s" % (tree, p.stderr.strip()[-300:]))
    return json.loads(p.stdout.strip().splitlines()[-1])


def contract(write=False):
    c = contract_of(ROOT)
    if write: _write(CONTRACT, {**c, "from_version": version(), "when": _now()})
    return c


def contract_diff(dev_tree):
    base = _read(CONTRACT, None)
    if not base: raise ChannelError("falta releases/api_contract.json (executar `release init`)")
    new = contract_of(dev_tree); out = []
    bs = {(m, p): s for m, p, s in base["routes"]}; ns = {(m, p): s for m, p, s in new["routes"]}
    for k, s in bs.items():
        if k not in ns: out.append("rota removida: %s %s" % k)
        elif ns[k] != s: out.append("permissão alterada em %s %s: %s -> %s" % (k[0], k[1], s, ns[k]))
    bd = {(r, tuple(m)): s for r, m, s in base["dyn"]}; nd = {(r, tuple(m)): s for r, m, s in new["dyn"]}
    out += ["rota dinâmica removida/alterada: %s" % (k[0],) for k, s in bd.items() if nd.get(k) != s]
    miss = [m for m in base.get("models", []) if m not in new["models"]]
    out += ["identificador de modelo removido: " + m for m in miss]
    return out, base, new


# ------------------------------------------------------------------ dev stack
def _dev_env():
    d = DEV / "aurora_unified" / "data"
    if not str(d.resolve()).startswith(str(DEV.resolve())): raise ChannelError("dados de DEV fora de dev/")
    return {"AUA_CHANNEL": "development", "AUA_DEV_ROOT": str(DEV), "AUA_DATA": str(d), "AUA_LOGS": str(DEV / "aurora_unified" / "logs"),
            "AUA_CORE_URL": "http://127.0.0.1:%d" % DEV_PORTS["core"], "AUA_WORKER_URL": "http://127.0.0.1:%d" % DEV_PORTS["worker"],
            "AUA_WORKER_PORT": str(DEV_PORTS["worker"]), "AUA_GATEWAY_PORT": str(DEV_PORTS["gateway"]),
            "AUA_YIELD_FILE": str(ROOT / "aurora_unified" / "data" / "gateway.json"),     # STABLE heartbeat: DEV yields while clients are served
            "AUA_GEN_TIMEOUT": "30", "AUA_MAX_TOKENS_CAP": "256", "AUA_MAX_CONC": "1", "AUA_INFLIGHT": "1", "PYTHONDONTWRITEBYTECODE": "1"}


def _spawn(cmd, env, cwd, log):
    kw = {}
    if os.name == "nt": kw["creationflags"] = 0x00004000 | 0x00000200 | 0x08000000      # BELOW_NORMAL | NEW_PROCESS_GROUP | NO_WINDOW
    else: kw["preexec_fn"] = lambda: os.nice(10); kw["start_new_session"] = True
    Path(log).parent.mkdir(parents=True, exist_ok=True)
    return subprocess.Popen(cmd, cwd=str(cwd), env=env, stdout=open(log, "ab"), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **kw)


def dev_start():
    if not DEV.exists(): raise ChannelError("DEV não existe: executar `release init`")
    busy = [n for n, p in DEV_PORTS.items() if _alive(p)]
    if busy: raise ChannelError("portas de DEV já em uso: " + ", ".join(busy))
    e = _dev_env(); (DEV / "aurora_unified" / "data").mkdir(parents=True, exist_ok=True)
    keyf = DEV / "aurora_unified" / "data" / "dev_secrets.json"; sec = _read(keyf, None) or {"core": "dev-" + secrets.token_urlsafe(24), "worker": secrets.token_urlsafe(24)}; _write(keyf, sec)
    env = {**os.environ, **e, "AURORA_API_KEY": sec["core"], "AUA_CORE_KEY": sec["core"], "AUA_WORKER_TOKEN": sec["worker"]}
    py = _python(ROOT); cfg = _read(ROOT / "ops" / "aurora.config.json", {}); corepy = cfg.get("core_python") or py
    if not Path(corepy).exists(): corepy = py
    rc = os.environ.get("AUA_RC_DIR") or str(DEV / "experimental" / "rc575" if (DEV / "experimental" / "rc575").exists() else ROOT / "experimental" / "rc575")
    env["AUA_RC_DIR"] = rc; env.setdefault("AUA_ENGINES_DIR", str(DEV / "engines" if (DEV / "engines").exists() else ROOT / "engines"))
    lg = DEV / "aurora_unified" / "logs"; procs = {}
    procs["worker"] = _spawn([py, "-B", "worker.py"], env, DEV / "aurora_unified", lg / "dev_worker.out")
    procs["core"] = _spawn([corepy, "-B", "-m", "uvicorn", "server.main:app", "--host", "127.0.0.1", "--port", str(DEV_PORTS["core"])], env, DEV, lg / "dev_core.out")
    t0 = time.time()
    while time.time() - t0 < 40 and not _alive(DEV_PORTS["core"]): time.sleep(0.5)
    procs["gateway"] = _spawn([py, "-B", "run_gateway.py"], env, DEV / "aurora_unified", lg / "dev_gateway.out")
    while time.time() - t0 < 60 and not (_alive(DEV_PORTS["gateway"]) and _alive(DEV_PORTS["worker"])): time.sleep(0.5)
    _write(DEV / "aurora_unified" / "data" / "dev_state.json", {"pids": {k: v.pid for k, v in procs.items()}, "started": _now(), "commit": head(DEV)})
    ok = all(_alive(p) for p in DEV_PORTS.values()); log_event("dev-start", ok=ok, by="cli", commit=head(DEV)[:12])
    return {"ok": ok, "ports": DEV_PORTS, "up": {k: _alive(v) for k, v in DEV_PORTS.items()}}


def dev_stop():
    import psutil
    n = 0
    for port in DEV_PORTS.values():                       # only DEV ports: never touches STABLE processes
        for c in psutil.net_connections(kind="tcp"):
            if c.status == "LISTEN" and c.laddr.port == port and c.pid:
                try:
                    p = psutil.Process(c.pid)
                    if str(DEV.resolve()) not in " ".join(p.cmdline() + [p.cwd()]): continue      # safety: must belong to the DEV tree
                    for ch in p.children(recursive=True): ch.kill()
                    p.kill(); n += 1
                except psutil.Error: pass
    t0 = time.time()
    while time.time() - t0 < 15 and any(_alive(p) for p in DEV_PORTS.values()): time.sleep(0.3)
    log_event("dev-stop", by="cli", stopped=n); return {"stopped": n, "ports_free": not any(_alive(p) for p in DEV_PORTS.values())}


def dev_key(scopes=None):
    """Throw-away key in the DEV key store only (never in STABLE)."""
    code = "import keystore,json,sys;k,i=keystore.create('regression',scopes=%r,rate_chat=600,max_conc=4);print(json.dumps([k,i]))" % (scopes or ["chat", "calc", "embeddings", "files", "documents", "vision", "plans", "memory", "orchestrate"])
    p = subprocess.run([_python(ROOT), "-c", code], cwd=str(DEV / "aurora_unified"), env={**os.environ, **_dev_env()}, capture_output=True, text=True, timeout=30)
    if p.returncode: raise ChannelError("chave DEV: " + p.stderr[-200:])
    return json.loads(p.stdout.strip().splitlines()[-1])


# ------------------------------------------------------------------ checkpoints
def checkpoint(label="manual", by="cli"):
    if not DEV.exists(): raise ChannelError("DEV não existe")
    git("add", "-A", cwd=DEV); ch = dirty(DEV)
    if ch: git("-c", "user.name=Aurora DEV", "-c", "user.email=dev@aurora.local", "commit", "-q", "-m", "checkpoint: " + label[:80], cwd=DEV)
    tag = "dev-cp-" + _ts(); n = 1
    while git("tag", "-l", tag, cwd=DEV): n += 1; tag = "dev-cp-%s-%d" % (_ts(), n)
    git("tag", "-a", tag, "-m", label[:80], cwd=DEV)
    log_event("checkpoint", tag=tag, commit=head(DEV)[:12], note=label[:80], by=by, changed=len(ch)); return {"tag": tag, "commit": head(DEV)[:12], "committed": bool(ch)}


def restore_checkpoint(tag, by="cli"):
    if tag not in git("tag", "-l", "dev-cp-*", cwd=DEV).splitlines(): raise ChannelError("checkpoint desconhecido")
    saved = checkpoint("antes de restaurar " + tag, by)                      # nothing is ever lost
    git("reset", "--hard", tag, cwd=DEV); log_event("dev-restore", tag=tag, saved=saved["tag"], by=by); return {"restored": tag, "previous_state_saved_as": saved["tag"]}


# ------------------------------------------------------------------ regression
def _call(port, method, path, key=None, body=None, timeout=60):
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Content-Type": "application/json", **({"Authorization": "Bearer " + key} if key else {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r: return r.status, r.read()
    except urllib.error.HTTPError as e: return e.code, e.read()
    except Exception: return 0, b""


def run_regression(by="cli", ports=None, tree=None, chat=True):
    """Gate before any promotion: contract (no endpoint/model/permission removed) + live probes of the DEV gateway + isolation checks."""
    ports = ports or DEV_PORTS; tree = tree or DEV; res = []
    def t(n, ok, info=""): res.append({"test": n, "ok": bool(ok), "info": str(info)[:200]})
    h = head(tree)
    if ports == DEV_PORTS and tree == DEV and not dirty(tree):        # always test the commit that would be promoted
        run = _read(DEV / "aurora_unified" / "data" / "dev_state.json", {}).get("commit")
        if run != h or not all(_alive(p) for p in DEV_PORTS.values()):
            dev_stop()
            try: dev_start()
            except ChannelError as e: t("DEV arrancou com o commit a testar", False, e)
    t("árvore DEV sem alterações por submeter (o teste corresponde a um commit)", not dirty(tree), dirty(tree)[:3])
    comp = subprocess.run([_python(ROOT), "-m", "compileall", "-q", "server", "aurora_unified"], cwd=str(tree), capture_output=True, text=True, timeout=180)
    t("todo o código Python compila", comp.returncode == 0, comp.stdout[-200:] + comp.stderr[-200:])
    try:
        diff, base, new = contract_diff(tree); t("contrato da API: nenhuma rota, permissão ou modelo removido/alterado", not diff, diff[:5])
        t("identificadores aurora-fast e aurora-pro preservados", {"aurora-fast", "aurora-pro"} <= set(new["models"]))
    except ChannelError as e: t("contrato da API", False, e); base = {"routes": []}
    t("DEV a correr o commit testado (reiniciar DEV após alterações)", _read(DEV / "aurora_unified" / "data" / "dev_state.json", {}).get("commit") == h or not all(_alive(p) for p in ports.values()), _read(DEV / "aurora_unified" / "data" / "dev_state.json", {}).get("commit", "?")[:12])
    t("DEV a correr em portas distintas das de STABLE", all(_alive(p) for p in ports.values()) and not set(ports.values()) & set(STABLE_PORTS.values()), ports)
    if all(_alive(p) for p in ports.values()):
        try: key, kid = dev_key()
        except ChannelError as e: t("chave de teste na base DEV", False, e); key = None
        if key:
            gw = ports["gateway"]; leg = None
            st, _ = _call(gw, "GET", "/v1/models", None); t("sem chave -> 401", st == 401, st)
            st, b = _call(gw, "GET", "/v1/models", key); ids = [m["id"] for m in json.loads(b).get("data", [])] if st == 200 else []
            t("GET /v1/models inclui aurora-fast e aurora-pro", {"aurora-fast", "aurora-pro"} <= set(ids), ids)
            bad = []
            for m, p, s in base["routes"]:
                if m == "GET": st, _ = _call(gw, m, p, key, timeout=30); ok = st == 200
                else: st, _ = _call(gw, m, p, key, {}, timeout=30); ok = st in (400, 413, 415, 422, 200, 201)    # body-less probe: validation error or creation (201, e.g. POST /v1/conversations) = route alive
                if not ok: bad.append("%s %s -> %s" % (m, p, st))
            t("todas as rotas do contrato respondem (%d)" % len(base["routes"]), not bad, bad[:4])
            for ch in (("/admin/api/keys", "GET"), ("/admin", "GET"), ("/v1/system", "GET"), ("/v1/guardian/status", "GET")):
                st, _ = _call(gw, ch[1], ch[0], key); t("gateway DEV não expõe %s (%s)" % (ch[0], st), st in (401, 403, 404), st)
            if chat:
                for m in ("aurora-fast", "aurora-pro"):
                    st, b = _call(gw, "POST", "/v1/chat/completions", key, {"model": m, "messages": [{"role": "user", "content": "Olá"}], "max_tokens": 8}, timeout=120)
                    t("chat com %s" % m, st == 200 and b and "choices" in json.loads(b), st)
            dd = str(DEV / "aurora_unified" / "data" / "keys.json"); sd = ROOT / "aurora_unified" / "data" / "keys.json"
            stable_hashes = {k["hash"] for k in _read(sd, {"keys": []}).get("keys", [])}; dev_hashes = {k["hash"] for k in _read(dd, {"keys": []}).get("keys", [])}
            t("isolamento: nenhuma chave de STABLE existe na base DEV", not (stable_hashes & dev_hashes))
            subprocess.run([_python(ROOT), "-c", "import keystore;keystore.revoke(%r)" % kid], cwd=str(DEV / "aurora_unified"), env={**os.environ, **_dev_env()}, capture_output=True)
    rep = {"commit": h, "version": version(tree), "when": _now(), "by": by, "passed": all(r["ok"] for r in res), "results": res}
    _write(REL / "regression" / (h + ".json"), rep); log_event("regression", ok=rep["passed"], commit=h[:12], by=by, failed=[r["test"] for r in res if not r["ok"]][:5])
    return rep


# ------------------------------------------------------------------ approval / promotion / activation / rollback
def approve(commit=None, by="admin", note=""):
    h = commit or head(DEV)
    reg = _read(REL / "regression" / (h + ".json"), None)
    if not reg or not reg["passed"]: raise ChannelError("sem teste de regressão aprovado para o commit %s: executar `release regression` primeiro" % h[:12])
    if h != head(DEV) or dirty(DEV): raise ChannelError("o commit aprovado tem de ser o HEAD limpo de DEV")
    ap = _read(REL / "approvals.json", {}); ap[h] = {"by": by, "when": _now(), "note": note[:200], "version": version(DEV)}; _write(REL / "approvals.json", ap)
    log_event("approve", commit=h[:12], by=by, note=note[:200]); return ap[h]


def _sha(p):
    h = hashlib.sha256(); h.update(Path(p).read_bytes()); return h.hexdigest()


def backup(reason):
    """Verifiable backup of STABLE: code archive of the current commit + runtime data (keys, ledger, usage) + manifest with SHA-256."""
    d = REL / "backups" / ("%s-%s" % (_ts(), reason)); n = 1
    while d.exists(): n += 1; d = REL / "backups" / ("%s-%s-%d" % (_ts(), reason, n))
    d.mkdir(parents=True)
    code = d / "code.tar"; git("archive", "--format=tar", "-o", str(code), "HEAD")
    data = ROOT / "aurora_unified" / "data"; man = {"when": _now(), "reason": reason, "commit": head(), "version": version(), "files": {"code.tar": _sha(code)}}
    dd = d / "data"
    if data.exists():
        shutil.copytree(data, dd, ignore=shutil.ignore_patterns("*.tmp", "*.lock", "control", "gateway.json"))
        for f in dd.rglob("*"):
            if f.is_file(): man["files"]["data/" + f.relative_to(dd).as_posix()] = _sha(f)
    _write(d / "manifest.json", man)
    bad = [k for k, v in man["files"].items() if _sha(d / k) != v]
    if bad: raise ChannelError("backup não verificado: " + ", ".join(bad[:3]))
    return d


def _restart(cfg):
    cmd = cfg.get("restart_cmd") or ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "AURORA.ps1"), "restart", "-Yes"]
    p = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=600); return p.returncode == 0, (p.stdout + p.stderr)[-300:]


def _stable_smoke():
    """Post-activation check against the real STABLE gateway (no secrets: unauthenticated + liveness)."""
    t0 = time.time()
    while time.time() - t0 < 90:
        st, b = _call(STABLE_PORTS["gateway"], "GET", "/health")
        if st in (200, 401) and _alive(STABLE_PORTS["core"]) and _alive(STABLE_PORTS["worker"]): return True
        time.sleep(2)
    return False


def promote(confirm, by="cli"):
    """PREPARES activation only: checks approval + regression + clean trees, takes the backup. Nothing live changes."""
    h = head(DEV)
    if confirm != h[:12]: raise ChannelError("confirmação: indicar os 12 primeiros caracteres do commit (%s)" % h[:12])
    ap = _read(REL / "approvals.json", {}).get(h); reg = _read(REL / "regression" / (h + ".json"), None)
    if not ap: raise ChannelError("commit sem aprovação")
    if not reg or not reg["passed"]: raise ChannelError("commit sem regressão aprovada")
    if dirty(DEV): raise ChannelError("DEV tem alterações por submeter")
    if dirty(tracked_only=True): raise ChannelError("STABLE tem alterações diretas (drift): %s. Incorporá-las em DEV primeiro." % dirty(tracked_only=True)[:3])
    if subprocess.run(["git", "merge-base", "--is-ancestor", "HEAD", h], cwd=str(ROOT)).returncode != 0:
        raise ChannelError("STABLE tem commits que DEV não contém: fazer merge de %s em DEV, repetir regressão e aprovação" % live_branch())
    b = backup("pre-promote"); n = len(tags("stable-*")) + 1
    pend = {"commit": h, "tag": "stable-%04d" % n, "version": version(DEV), "approved_by": ap["by"], "backup": str(b), "from": head()[:12], "prepared": _now(), "by": by}
    _write(REL / "pending.json", pend); log_event("promote-prepared", commit=h[:12], tag=pend["tag"], by=by, backup=b.name); return pend


def activate(confirm, by="cli", restart=True):
    pend = _read(REL / "pending.json", None)
    if not pend: raise ChannelError("nada preparado: executar `release promote`")
    if confirm != pend["tag"]: raise ChannelError("confirmação: indicar a tag %s" % pend["tag"])
    if head(DEV) != pend["commit"] or dirty(DEV): raise ChannelError("DEV mudou desde a preparação")
    if dirty(tracked_only=True): raise ChannelError("STABLE com alterações diretas")
    prev = head(); b = backup("pre-activate")
    git("merge", "--ff-only", pend["commit"])                                   # the ONLY place where the live tree changes
    git("tag", "-a", pend["tag"], "-m", "STABLE %s (aprovado por %s)" % (pend["version"], pend["approved_by"]))
    log_event("activate-code", commit=pend["commit"][:12], tag=pend["tag"], by=by, previous=prev[:12], backup=b.name)
    cfg = _read(ROOT / "ops" / "aurora.config.json", {})
    if restart:
        ok, out = _restart(cfg); good = ok and _stable_smoke()
        if not good:
            git("tag", "-d", pend["tag"], check=False); log_event("activate-failed", ok=False, tag=pend["tag"], by=by, detail=out[-150:]); rb = rollback(prev, by="auto", restart=True, reason="falha após ativação")
            return {"activated": False, "rolled_back_to": rb["to"], "detail": out[-150:]}
    try: contract(write=True)
    except ChannelError: pass
    (REL / "pending.json").unlink(missing_ok=True); log_event("activate", tag=pend["tag"], commit=pend["commit"][:12], version=pend["version"], by=by, restarted=restart, previous=prev[:12])
    return {"activated": True, "tag": pend["tag"], "version": pend["version"]}


def rollback(target=None, by="cli", restart=True, reason="manual", restore_data=False):
    """Back to a previous STABLE tag (default: the one before the current). The pre-rollback state is backed up first."""
    ts = tags("stable-*"); cur = head()
    if target is None:
        prev = [t for t in ts if git("rev-list", "-n1", t) != cur]
        if not prev: raise ChannelError("não há versão STABLE anterior")
        target = prev[0]
    if target not in ts and not (len(target) >= 7 and git("cat-file", "-t", target, check=False) == "commit"): raise ChannelError("destino desconhecido")
    b = backup("pre-rollback"); git("reset", "--hard", target)
    if restore_data:
        for f in ("keys.json", "validation_ledger.json"):
            src = b / "data" / f
            if src.exists(): pass       # data restore is deliberate and manual: keys created after the backup must never be dropped silently
    log_event("rollback", from_=cur[:12], to=head()[:12], target=target, by=by, reason=reason, backup=b.name)
    if restart:
        ok, out = _restart(_read(ROOT / "ops" / "aurora.config.json", {})); log_event("rollback-restart", ok=ok, detail=out[-150:])
    return {"to": head()[:12], "backup": str(b)}


# ------------------------------------------------------------------ CLI
def main(argv):
    try:
        g, a = argv[0], argv[1:]; sub = a[0] if a else "status"; opt = {x.split("=", 1)[0]: (x.split("=", 1) + [""])[1] for x in a[1:] if x.startswith("--")}; pos = [x for x in a[1:] if not x.startswith("--")]
        if g == "dev":
            out = {"start": dev_start, "stop": dev_stop, "status": lambda: status()["development"], "checkpoint": lambda: checkpoint(" ".join(pos) or "manual"),
                   "checkpoints": lambda: status()["development"].get("checkpoints"), "restore": lambda: restore_checkpoint(pos[0])}[sub]()
        else:
            out = {"status": status, "init": init, "history": history, "contract": lambda: contract(write="--write" in a), "regression": run_regression,
                   "approve": lambda: approve(by=opt.get("by", "cli"), note=opt.get("note", "")), "promote": lambda: promote(pos[0] if pos else ""),
                   "activate": lambda: activate(pos[0] if pos else "", restart="--no-restart" not in a), "rollback": lambda: rollback(pos[0] if pos else None, restart="--no-restart" not in a),
                   "backups": lambda: status().get("backups")}[sub]()
        print(json.dumps(out, indent=2, ensure_ascii=False, default=str)); return 0 if not isinstance(out, dict) or out.get("passed", out.get("ok", True)) is not False else 1
    except (ChannelError, KeyError, IndexError) as e:
        print("ERRO:", e if isinstance(e, ChannelError) else "comando inválido: " + " ".join(argv)); return 2
