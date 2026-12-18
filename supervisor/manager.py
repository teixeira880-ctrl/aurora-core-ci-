"""Component manager: lifecycle, real health, dependencies, ordered start/stop, controlled drain, watchdog with circuit-breaker, history."""
import asyncio, json, os, re, shutil, subprocess, sys, time
from pathlib import Path
import httpx, psutil
from . import procs, secrets_store as sec
from .tunnel import Tunnel, TunnelError

ROOT = Path(os.environ.get("AUA_ROOT") or Path(__file__).resolve().parent.parent).resolve()
AU = ROOT / "aurora_unified"
for _p in (str(ROOT), str(AU)):
    if _p not in sys.path: sys.path.append(_p)
import aua_defs, admin_auth                                           # noqa: E402

DATA = aua_defs.DATA
LOGS = Path(os.environ.get("AUA_LOGS") or AU / "logs")
NT = os.name == "nt"
ORDER = ["ollama", "worker", "core", "gateway"]                       # start order; stop is the reverse. Tunnel is separate (needs gateway).
DEPS = {"ollama": [], "worker": ["ollama"], "core": ["ollama"], "gateway": ["core", "worker"], "tunnel": ["gateway"]}
LABEL = {"ollama": "Ollama", "worker": "Worker RC5.9", "core": "Aurora Core (+ Guardian)", "gateway": "Aurora Unified Gateway", "tunnel": "Cloudflare Tunnel"}
DEFAULT_CFG = {"startup_mode": "manual", "runtime_mode": "local", "maintenance": False, "maintenance_message": "", "keep_awake": False,
               "ports": {"dashboard": 8090, "core": 8000, "gateway": 8001, "worker": 8002, "ollama": 11434},
               "tunnel": {"mode": "quick", "auto_reconnect": True, "with_aurora": False, "named_hostname": "", "cloudflared": ""},
               "restart": {"auto_recover": True, "max": 4, "window_s": 600}, "ollama": {"stop_with_aurora": True, "start_if_missing": True, "exe": ""},
               "drain_timeout_s": 60, "backups": {"auto": False, "interval_h": 24, "keep": 7}}


class OpError(Exception): pass


def _merge(a, b):
    for k, v in b.items(): a[k] = _merge(a.get(k, {}), v) if isinstance(v, dict) and isinstance(a.get(k), dict) else v
    return a


class Manager:
    def __init__(self):
        self.ROOT, self.LOGS, self.DATA = ROOT, LOGS, DATA
        self.cfg_file, self.state_file, self.hist_file = DATA / "supervisor.json", DATA / "supervisor_state.json", DATA / "supervisor_history.jsonl"
        c = json.loads(json.dumps(DEFAULT_CFG)); self.cfg = _merge(c, procs.read_json(self.cfg_file, {})); self.ports = self.cfg["ports"]
        self.state = procs.read_json(self.state_file, {}); self.st = {}; self.busy = {}; self.locks = {k: asyncio.Lock() for k in (*ORDER, "tunnel", "aurora")}
        for cid in (*ORDER, "tunnel"):
            s = self.state.get(cid, {}); self.st[cid] = {"state": "OFFLINE", "desired": bool(s.get("desired")), "rec": s.get("rec"), "last_error": "", "since": int(time.time()),
                                                        "restarts": [], "fail_streak": 0, "circuit": False, "adopted": False, "detail": ""}
        self.tunnel = Tunnel(self); self.started = time.time(); self.jobs = {}; self.stopping_all = False; self._awake = None
        self.wtok = None; self.probes = {}; self.guard = {"t": 0}; self.exited = set(); self.pc = {}; self.deep = {}; self.plocks = {}; self.rlock = asyncio.Lock(); self.bg = False; self.fresh_t = 0
        self.metrics = {}; self.found = {}; self._pobj = {}; self._smic = {"t": 0, "v": {}}; self.tinfo = None; self.tinfo_t = 0; self._snap = None; self.snap_t = 0; self._http_client = None

    # ------------------------------------------------------------------ persistence / history
    def save_cfg(self): procs.write_json(self.cfg_file, self.cfg)
    def save_state(self):
        for cid, s in self.st.items(): self.state.setdefault(cid, {}).update(desired=s["desired"], rec=s["rec"])
        procs.write_json(self.state_file, self.state)

    def log(self, action, comp="", ok=True, detail="", by="supervisor"):
        try:
            with open(self.hist_file, "a", encoding="utf-8") as f: f.write(json.dumps({"t": int(time.time()), "when": time.strftime("%Y-%m-%d %H:%M:%S"), "action": action, "component": comp, "ok": ok, "detail": str(detail)[:300], "by": by}, ensure_ascii=False) + "\n")
        except OSError: pass

    def history(self, n=100):
        try: rows = [json.loads(l) for l in self.hist_file.read_text(encoding="utf-8").splitlines()[-n:] if l.strip()]
        except OSError: rows = []
        return rows[::-1]

    def set_busy(self, cid, v):
        if v: self.busy[cid] = v
        else: self.busy.pop(cid, None)
        if self.st[cid]["state"] != (v or self.st[cid]["state"]): self.st[cid]["state"] = v; self.snap_t = time.time(); self._snap = self.snapshot()      # the dashboard sees «A iniciar…» at once

    def admin_configured(self): return admin_auth.configured()

    # ------------------------------------------------------------------ interpreters / specs
    def _ops(self): return procs.read_json(ROOT / "ops" / "aurora.config.json", {})

    REQ = {"core": ("fastapi", "uvicorn", "httpx", "psutil"), "gateway": ("fastapi", "uvicorn", "httpx"), "worker": ()}

    def missing(self, py, mods):
        """Modules a given interpreter lacks (None if the interpreter cannot run). Cached 60 s; never imports the modules (find_spec only)."""
        key = (str(py), tuple(mods)); c = getattr(self, "_depc", {}).get(key)
        if c and time.time() - c[0] < 60: return c[1]
        import subprocess
        try:
            r = subprocess.run([str(py), "-I", "-c", "import importlib.util,sys;print(','.join(m for m in sys.argv[1:] if importlib.util.find_spec(m) is None))", *mods], capture_output=True, text=True, timeout=30, **({"creationflags": 0x08000000} if NT else {}))
            out = None if r.returncode else [m for m in r.stdout.strip().split(",") if m]
        except (OSError, subprocess.SubprocessError): out = None
        self.__dict__.setdefault("_depc", {})[key] = (time.time(), out); return out

    def pythons(self):
        """Interpreter per component, DEPENDENCY-VERIFIED (the global Python is never assumed to have fastapi/uvicorn). core/gateway: first of [.venv, ops core_python] that has every module."""
        sub = "Scripts/python.exe" if NT else "bin/python"
        venv = os.environ.get("AUA_SV_VENV_PY") or str(ROOT / ".venv" / sub); ops = self._ops(); vision = os.environ.get("AUA_SV_VISION_PY") or str(ROOT / ".venv-vision" / sub)
        cands = [c for c in (os.environ.get("AUA_SV_CORE_PY"), venv, ops.get("core_python")) if c and Path(c).exists()]
        core = next((c for c in cands if self.missing(c, self.REQ["core"]) == []), cands[0] if cands else venv)
        return {"core": core, "venv": venv, "vision": vision}

    def deps_report(self):
        py = self.pythons(); rows = []
        for cid, interp in (("core", py["core"]), ("gateway", py["venv"]), ("worker", py["vision"])):
            ok_exe = Path(interp).exists(); miss = self.missing(interp, self.REQ[cid]) if ok_exe else None
            rows.append({"component": cid, "python": interp, "exists": ok_exe, "missing": miss, "ok": ok_exe and miss == []})
        return rows

    def core_key(self): return sec.ensure("core_key", 32)

    def worker_token(self):
        t = sec.get("worker_token")
        if not t: t = sec.ensure("worker_token", 32)
        return t

    def spec(self, cid):
        P, py = self.ports, self.pythons(); base = {k: v for k, v in os.environ.items() if k not in ("AURORA_API_KEY", "AUA_CORE_KEY", "AUA_WORKER_TOKEN", "TUNNEL_TOKEN")}
        base.update(PYTHONDONTWRITEBYTECODE="1", AUA_DATA=str(DATA), AUA_LOGS=str(LOGS), AUA_CHANNEL="stable", AUA_CORE_URL="http://127.0.0.1:%d" % P["core"],
                    AUA_WORKER_URL="http://127.0.0.1:%d" % P["worker"], AUA_WORKER_PORT=str(P["worker"]), AUA_GATEWAY_PORT=str(P["gateway"]))
        base.pop("AUA_DEV_ROOT", None)
        if cid == "core":
            contact_var = "AURORA_RESEARCH_CONTACT"
            if NT and not base.get(contact_var):
                # The supervisor may have started before Windows updated the user environment.
                import winreg
                try:
                    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as env:
                        contact = winreg.QueryValueEx(env, contact_var)[0]
                    if isinstance(contact, str) and contact.strip():
                        base[contact_var] = contact
                except OSError:
                    pass
            return {"cmd": [py["core"], "-B", "-m", "uvicorn", "server.main:app", "--host", "127.0.0.1", "--port", str(P["core"])], "env": dict(base, AURORA_API_KEY=self.core_key()), "cwd": ROOT, "marker": "server.main:app", "port": P["core"], "log": LOGS / "core.out"}
        if cid == "worker":
            return {"cmd": [py["vision"], "-B", str(AU / "worker.py")], "env": dict(base, AUA_WORKER_TOKEN=self.worker_token()), "cwd": AU, "marker": "worker.py", "port": P["worker"], "log": LOGS / "worker.out"}
        if cid == "gateway":
            return {"cmd": [py["venv"], "-B", str(AU / "run_gateway.py")], "env": dict(base, AUA_CORE_KEY=self.core_key(), AUA_WORKER_TOKEN=self.worker_token()), "cwd": AU, "marker": "run_gateway.py", "port": P["gateway"], "log": LOGS / "gateway.out"}
        if cid == "ollama":
            exe = self.cfg["ollama"].get("exe") or shutil.which("ollama") or (str(Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama.exe") if NT else "")
            return {"cmd": [exe, "serve"], "env": base, "cwd": ROOT, "marker": "ollama", "port": P["ollama"], "log": LOGS / "ollama.out", "exe": exe}
        raise OpError("componente desconhecido")

    def health_url(self, cid):
        P = self.ports
        return {"core": "http://127.0.0.1:%d/health" % P["core"], "gateway": "http://127.0.0.1:%d/health" % P["gateway"], "worker": "http://127.0.0.1:%d/health" % P["worker"], "ollama": "http://127.0.0.1:%d/api/version" % P["ollama"]}.get(cid)

    # ------------------------------------------------------------------ discovery / health
    def find(self, cid):
        """The live process of a component: ours (pid+create_time) or an adoptable Aurora one already listening on its port."""
        s = self.st[cid]; p = procs.proc_of(s["rec"])
        if p: return p
        if cid in ("tunnel",): return None
        port = self.ports[cid]
        for l in procs.listeners(port):
            d = procs.describe(l["pid"]); sp = self.spec(cid) if cid != "ollama" else None
            marker = (sp["marker"] if sp else "ollama").lower()
            if marker in d["cmd"].lower().replace("\\", "/") or (cid == "ollama" and "ollama" in d["name"].lower()):
                try: pp = psutil.Process(l["pid"])
                except psutil.Error: continue
                s["rec"] = {"pid": l["pid"], "created": pp.create_time(), "marker": marker, "cmd": [d["name"]], "started": int(pp.create_time()), "adopted": True}; s["adopted"] = True; self.save_state(); return pp
        return None

    def foreign_on_port(self, cid):
        listeners = procs.listeners(self.ports[cid])
        if not listeners:
            return None
        owner = self.find(cid)
        descendants = set()
        if owner and any(l["pid"] != owner.pid for l in listeners):
            try: descendants = {p.pid for p in owner.children(recursive=True)}
            except psutil.Error: pass
        marker = (self.st[cid].get("rec") or {}).get("marker")
        for listener in listeners:
            pid = listener["pid"]
            if owner and pid == owner.pid:
                continue
            detail = procs.describe(pid)
            # Windows virtualenv launchers can own the Python child that opens the socket.
            if pid in descendants and marker and marker.lower() in detail["cmd"].lower().replace("\\", "/"):
                continue
            return detail
        return None

    async def _get(self, url, timeout, headers=None):
        """One local HTTP GET. trust_env=False: never route 127.0.0.1 through a system/user proxy (the Core itself does the same for Ollama).
        Returns (response|None, latency_ms, error-name|None)."""
        t = time.perf_counter()
        try:
            if self._http_client is None: self._http_client = httpx.AsyncClient(trust_env=False)
            r = await self._http_client.get(url, headers=headers, timeout=timeout)
            return r, int((time.perf_counter() - t) * 1000), None
        except httpx.TimeoutException: return None, int((time.perf_counter() - t) * 1000), "sem resposta em %ds" % timeout
        except Exception as e: return None, int((time.perf_counter() - t) * 1000), type(e).__name__

    async def _http(self, url, timeout=3):
        return (await self._get(url, timeout))[0]

    # ------------------------------------------------------------------ health: liveness (light, frequent) / readiness (real contract, slower) / dependencies
    async def health(self, cid):
        """Single-flight per component: a probe is never started while another one for the same component is still running (no overlapping probes, no pile-ups
        against a slow service). Returns (ready, detail); the full result is in self.probes[cid]."""
        lk = self.plocks.setdefault(cid, asyncio.Lock())
        if lk.locked():                                             # someone is already measuring: reuse that result instead of adding load
            async with lk: pass
            pc = self.pc.get(cid); return (pc["ok"], pc["d"]) if pc else (False, "sem medição")
        async with lk:
            t0 = time.perf_counter(); r = await self._health(cid); self.pc[cid] = {"ok": r[0], "d": r[1], "t": time.time(), "ms": int((time.perf_counter() - t0) * 1000)}; return r

    async def _health(self, cid):
        """Levels (self.probes[cid]['level']): closed = no listener · no_http = port open but no HTTP answer · slow = HTTP alive but the readiness contract is failing/slow ·
        dep = service answers but a dependency it needs is down · ready = fully operational.
        Liveness is a cheap request made on every cycle; the readiness/deep request (which may itself wait for a dependency) is rate-limited and its result reused."""
        if cid == "tunnel": return None
        port = self.ports[cid]; lst = await asyncio.to_thread(procs.listeners, port); pr = {"listening": bool(lst), "http": False, "level": "closed", "latency_ms": None, "live_ms": None, "ready": False}
        if cid == "gateway":            # every gateway route needs a client key and bad-key requests feed its global failure throttle: NEVER probe it over HTTP. Use TCP + its own 1 s heartbeat.
            hb = procs.read_json(DATA / "gateway.json", {}); fresh = bool(lst) and time.time() - hb.get("ts", 0) < 8
            pr.update(http=fresh, level="ready" if fresh else ("closed" if not lst else "no_http"), ready=fresh); d = "ok" if fresh else ("porta fechada" if not lst else "porta aberta, sem sinal de vida do gateway"); self.probes[cid] = {**pr, "detail": d}; return fresh, d
        if not lst: self.probes[cid] = {**pr, "detail": "porta %d fechada" % port}; self.deep.pop(cid, None); return False, "porta %d fechada" % port
        now = time.time(); dp = self.deep.get(cid); due = dp is None or now - dp["t"] > (self.cfg.get("deep_interval_s", 12) if dp["ready"] else 4)
        if cid == "ollama":
            lv, lms, lerr = await self._get("http://127.0.0.1:%d/api/version" % port, 4); pr["live_ms"] = lms
            if lv is None: pr.update(level="no_http"); d = "porta aberta mas sem resposta HTTP (%s) — processo ativo ≠ servidor funcional" % (lerr or "?"); self.deep.pop(cid, None)
            else:
                if due:
                    r, ms, err = await self._get("http://127.0.0.1:%d/api/tags" % port, 8)
                    if r is not None and r.status_code == 200:
                        try: n = len(r.json().get("models") or [])
                        except ValueError: n = "?"
                        dp = self.deep[cid] = {"t": time.time(), "ready": True, "ms": ms, "d": "ok · %s modelo(s)" % n}
                    else: dp = self.deep[cid] = {"t": time.time(), "ready": False, "ms": ms, "d": "servidor HTTP ativo mas /api/tags %s" % ("→ HTTP %d" % r.status_code if r is not None else "sem resposta (%s)" % err)}
                pr.update(http=True, latency_ms=dp["ms"], level="ready" if dp["ready"] else "slow", ready=dp["ready"]); d = dp["d"] + (" · %d ms" % dp["ms"] if dp["ready"] else "")
        elif cid == "core":
            lv, lms, lerr = await self._get("http://127.0.0.1:%d/live" % port, 3); pr["live_ms"] = lms
            if lv is not None and lv.status_code == 200: pr["http"] = True
            elif lv is not None and lv.status_code == 404: due = True            # older Core without /live: /health is then the only (heavier) signal
            else: due = False if lv is None else due
            if lv is None: pr.update(level="no_http"); d = "porta aberta mas sem resposta HTTP (%s)" % (lerr or "?"); self.deep.pop(cid, None)
            else:
                if due:        # the Core's /health itself waits up to 5 s for Ollama /api/tags: our timeout must be larger
                    r, ms, err = await self._get("http://127.0.0.1:%d/health" % port, 12)
                    if r is not None and r.status_code == 200: dp = self.deep[cid] = {"t": time.time(), "level": "ready", "ready": True, "ms": ms, "d": "ok"}
                    elif r is not None and r.status_code == 503: dp = self.deep[cid] = {"t": time.time(), "level": "dep", "ready": False, "ms": ms, "d": "Core ativo; o servidor de modelos (Ollama) não respondeu ao Core"}
                    elif r is not None: dp = self.deep[cid] = {"t": time.time(), "level": "slow", "ready": False, "ms": ms, "d": "HTTP %d em /health" % r.status_code}
                    else: dp = self.deep[cid] = {"t": time.time(), "level": "slow", "ready": False, "ms": ms, "d": "/health sem resposta (%s) mas o Core responde (ocupado?)" % err}
                    pr["http"] = True
                dp = self.deep.get(cid) or {"level": "slow", "ready": False, "ms": None, "d": "sem verificação de prontidão ainda"}
                pr.update(http=True, latency_ms=dp["ms"], level=dp["level"], ready=dp["ready"]); d = dp["d"] + (" · %d ms" % dp["ms"] if dp["ready"] and dp["ms"] is not None else "")
            await self._guardian_probe(pr)
        else:       # worker
            r, ms, err = await self._get("http://127.0.0.1:%d/health" % port, 6); pr["latency_ms"] = ms
            if r is not None and r.status_code == 200: pr.update(http=True, level="ready", ready=True); d = "ok"
            elif r is not None and r.status_code in (404, 501): pr.update(http=True, level="ready", ready=True); d = "ok (worker sem /health: código antigo)"
            elif r is not None: pr.update(http=True, level="slow"); d = "HTTP %d" % r.status_code
            else: pr.update(level="no_http"); d = "porta aberta mas sem resposta HTTP (%s)" % (err or "a carregar modelos?")
        self.probes[cid] = {**pr, "detail": d}; return pr["ready"], d

    async def _guardian_probe(self, core_pr):
        """The Guardian lives inside the Core. Its state is independent of the Core's: a monitoring failure (no authorisation, timeout of the status call) is
        «estado desconhecido», never «indisponível»; it is only «degradado» when a critical dependency of the Core is down, and never «operacional» then."""
        g = self.guard; now = time.time()
        if now - g["t"] < 15: return
        g["t"] = now; r, ms, err = await self._get("http://127.0.0.1:%d/v1/guardian/status" % self.ports["core"], 6, {"Authorization": "Bearer " + self.core_key()})
        if r is not None and r.status_code == 200:
            try: j = r.json()
            except ValueError: j = {}
            g.update(ok_t=now, fails=0, active=j.get("active"), max_active=j.get("max_active"), ms=ms, err=None)
        elif r is not None and r.status_code == 401: g.update(fails=g.get("fails", 0) + 1, err="monitorização sem autorização (Core adotado com outra chave)", unauth=True, ms=ms)
        else: g.update(fails=g.get("fails", 0) + 1, err=err or ("HTTP %d" % r.status_code), unauth=False, ms=ms)

    def guardian_state(self):
        """Independent Guardian state: operational / degraded / unavailable / starting / unknown (+ label in pt-PT and a concrete reason)."""
        g = self.guard; core = self.st["core"]; pr = self.probes.get("core") or {}; now = time.time()
        L = {"operational": "Operacional", "degraded": "Degradado", "unavailable": "Indisponível", "starting": "A iniciar", "unknown": "Estado desconhecido"}
        def out(st, why): return {"state": st, "label": L[st], "detail": why, "age_s": int(now - g["ok_t"]) if g.get("ok_t") else None, "active": g.get("active"), "max_active": g.get("max_active"), "latency_ms": g.get("ms")}
        if core["state"] in ("OFFLINE", "ERROR") or not pr.get("listening", core["state"] == "ONLINE"): return out("unavailable", "o Core (que aloja o Guardian) está desligado")
        if core["state"] == "STARTING": return out("starting", "o Core está a arrancar")
        fresh = g.get("ok_t") and now - g["ok_t"] < 45
        if pr.get("level") == "dep": return out("degraded", "o Guardian responde, mas o servidor de modelos (Ollama) está indisponível: não há inferência")
        if pr.get("level") in ("no_http",): return out("unavailable", "o Core não responde")
        if fresh and g.get("fails", 0) == 0:
            if pr.get("level") == "ready": return out("operational", "a aceitar e a ordenar pedidos")
            return out("degraded", "o Guardian responde mas o Core não está totalmente pronto")
        if g.get("unauth"): return out("unknown", g.get("err") or "sem autorização")
        if g.get("fails", 0) >= 1: return out("unknown", "a monitorização não obteve resposta (%s); isto não significa que o serviço falhou" % (g.get("err") or "?"))
        return out("unknown", "ainda sem medição")

    # ------------------------------------------------------------------ process discovery + resource metrics (thread: psutil/Win32 calls must never run on the event loop)
    def _discover(self):
        """{cid: psutil.Process|None} for the four engines, plus aggregated metrics. Runs in a worker thread."""
        found = {c: self.find(c) for c in ORDER}; met = {}; smi = self._smi()
        for cid, p in found.items():
            if p is not None:
                try: met[cid] = self._tree_metrics(p, smi)
                except psutil.Error: met[cid] = None
        return found, met

    def _tree_metrics(self, p, smi):
        """Memory/CPU/VRAM of a component = its WHOLE process tree. On Windows a venv's python.exe is a ~4 MiB launcher stub that spawns the real interpreter as a child, so
        measuring one pid (the stub) shows 4 MiB. We climb to the stub when `p` is the real child, then add every descendant (Ollama's model runners, uvicorn workers),
        counting each pid once. Values the OS can't give are None, never invented."""
        root = p
        try:
            par = p.parent()
            if par is not None and par.name().lower() == p.name().lower() and par.cmdline()[1:] == p.cmdline()[1:] and par.pid != 0: root = par
        except (psutil.Error, IndexError): pass
        procs_ = {root.pid: root}
        try:
            for c in root.children(recursive=True): procs_[c.pid] = c
        except psutil.Error: pass
        rss = cpu = 0.0; n = 0; vram = None
        for pid, x in list(procs_.items()):
            try:
                x = self._pobj.setdefault(pid, x); rss += x.memory_info().rss; cpu += x.cpu_percent(None); n += 1
                if smi and pid in smi: vram = (vram or 0) + smi[pid]
            except psutil.Error: continue
        for pid in [k for k in self._pobj if k not in procs_ and not psutil.pid_exists(k)]: self._pobj.pop(pid, None)
        return {"memory_mb": round(rss / 1048576), "cpu_pct": round(cpu / (psutil.cpu_count() or 1), 1), "procs": n, "vram_mb": vram, "pids": sorted(procs_)}

    def _smi(self):
        """{pid: used VRAM MiB} from nvidia-smi, cached 6 s; {} if unavailable or if the driver (Windows WDDM) doesn't report per-process memory."""
        c = self._smic
        if time.time() - c["t"] < 6: return c["v"]
        c["t"] = time.time(); c["v"] = {}; exe = shutil.which("nvidia-smi")
        if exe:
            try:
                o = subprocess.run([exe, "--query-compute-apps=pid,used_memory", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=4, check=True,
                                   creationflags=0x08000000 if NT else 0).stdout
                for ln in o.strip().splitlines():
                    a, _, b = ln.partition(",")
                    if a.strip().isdigit() and b.strip().replace(".", "").isdigit(): c["v"][int(a)] = float(b)
            except Exception: pass
        return c["v"]

    async def _tunnel_poll(self, found=None):
        """Cloudflared metrics, polled out of the status path (1.5 s timeouts, never inline in a dashboard request)."""
        try:
            if found is None:
                found = await asyncio.to_thread(self.tunnel.find)
            self.tinfo = await self.tunnel.info(found) if found else None
            self.tinfo_t = time.time()
        except Exception: self.tinfo = None

    async def refresh(self, fresh=False):
        """Recompute component states. In background mode (the service) this uses ONLY cached probe results and never touches the network: the probe loops keep the
        cache current, so this is cheap and can't overlap itself (single flight). Without background loops (tests/CLI) or with fresh=True it probes inline."""
        async with self.rlock:
            found, met = await asyncio.to_thread(self._discover); self.metrics = met; self.found = found
            alive = [c for c in ORDER if found[c]]
            if fresh: self.deep.clear(); self.guard["t"] = 0
            if not self.bg or fresh: await asyncio.gather(*(self.health(c) for c in alive))
            probes = {c: (self.pc[c]["ok"], self.pc[c]["d"]) for c in alive if c in self.pc}
            for cid in (*ORDER, "tunnel"):
                s = self.st[cid]; b = self.busy.get(cid)
                if cid == "tunnel":
                    f = (await asyncio.to_thread(self.tunnel.find)); s["adopted"] = bool(f) and not (s["rec"] and procs.proc_of(s["rec"]))
                    state = "ONLINE" if f else "OFFLINE"
                    if f:
                        if not self.bg and (self.tinfo is None or time.time() - self.tinfo_t > 3): await self._tunnel_poll(f)
                        inf = self.tinfo or {"warnings": [], "ready": None, "external_url": None}; rd = inf.get("ready") or {}
                        if inf["warnings"] and any("exposição indevida" in w for w in inf["warnings"]): state = "ERROR"; s["detail"] = "aponta para destino não autorizado"
                        elif rd and rd.get("readyConnections", 1) < 1: state = "DEGRADED"; s["detail"] = "sem ligações ativas ao Cloudflare"
                        else: s["detail"] = inf.get("external_url") or "endereço não detetável"
                    else: s["detail"] = ""; self.tinfo = None
                else:
                    p = found[cid]
                    if not p:
                        state = "OFFLINE"; s["fail_streak"] = 0; self.probes[cid] = {"listening": False, "http": False, "level": "closed", "ready": False, "detail": "sem processo"}; self.pc.pop(cid, None); self.deep.pop(cid, None)
                        rec = s["rec"] or {}; ec = procs.exit_code(rec.get("pid"))
                        if ec is not None and rec.get("pid") not in self.exited: self.exited.add(rec.get("pid")); self.log("process_exited", cid, False, "o processo %s terminou sozinho, código de saída %s" % (rec.get("pid"), ec))
                    else:
                        if cid not in probes: state = "STARTING"; s["detail"] = "à espera da primeira verificação"
                        else:
                            ok, d = probes[cid]; s["detail"] = d; lvl = self.probes[cid]["level"]; age = time.time() - p.create_time()
                            if ok: state = "ONLINE"; s["fail_streak"] = 0
                            elif lvl in ("closed", "no_http") and age < (150 if cid == "worker" else 90): state = "STARTING"; s["detail"] = "a arrancar (%ds): %s" % (age, d)     # young process: not a failure yet
                            elif lvl == "dep": state = "DEGRADED"; s["fail_streak"] = 0                                                             # alive and answering; a dependency is down: never a reason to kill it
                            else:
                                s["fail_streak"] += 1; state = "ONLINE" if (s["state"] == "ONLINE" and s["fail_streak"] < 2) else "DEGRADED"       # one lost probe is not an outage
                        if cid == "gateway" and state == "ONLINE" and self.cfg["maintenance"]: state = "MAINTENANCE"
                if b: state = b
                elif state == "OFFLINE" and s["circuit"]: state = "ERROR"
                elif state == "OFFLINE" and s["last_error"] and s["desired"]: state = "ERROR"
                if state != s["state"]: s["since"] = int(time.time()); self.log("state_%s" % state.lower(), cid, state not in ("ERROR",), s.get("detail") or s.get("last_error"))
                s["state"] = state
            self.snap_t = time.time(); self._snap = self.snapshot(); return self._snap

    def cached_snapshot(self):
        """What the dashboard reads: instantaneous, with its age. Never probes."""
        s = dict(self._snap or self.snapshot()); s["age_s"] = round(time.time() - self.snap_t, 1) if self.snap_t else None; s["stale"] = (s["age_s"] or 0) > 20
        s["monitor"] = {"loops": self.bg, "probe_ms": {c: (self.pc.get(c) or {}).get("ms") for c in ORDER}, "probe_age_s": {c: round(time.time() - self.pc[c]["t"], 1) for c in ORDER if c in self.pc}}
        return s

    def snapshot(self):
        comps = []; met = self.metrics or {}
        for cid in (*ORDER, "tunnel"):
            s = self.st[cid]; p = procs.proc_of(s["rec"]) if s["rec"] else None; m = met.get(cid) or {}
            comps.append({"id": cid, "label": LABEL[cid], "state": s["state"], "detail": s["detail"], "error": s["last_error"], "desired": s["desired"], "pid": p.pid if p else (s["rec"] or {}).get("pid") if s["state"] != "OFFLINE" else None,
                          "uptime_s": int(time.time() - p.create_time()) if p else None, "adopted": s["adopted"], "circuit_open": s["circuit"], "port": self.ports.get(cid) if cid != "tunnel" else None,
                          "memory_mb": m.get("memory_mb"), "cpu_pct": m.get("cpu_pct"), "vram_mb": m.get("vram_mb"), "procs": m.get("procs"), "deps": DEPS[cid], "probe": self.probes.get(cid)})
        return {"components": comps, "guardian": self.guardian_state(),
                "mode": {"startup": self.cfg["startup_mode"], "runtime": self.cfg["runtime_mode"], "maintenance": self.cfg["maintenance"], "keep_awake": self.cfg["keep_awake"], "keep_awake_active": self._awake is not None},
                "supervisor": {"pid": os.getpid(), "uptime_s": int(time.time() - self.started), "dashboard_port": self.ports["dashboard"], "busy": dict(self.busy), "stopping_all": self.stopping_all}}

    # ------------------------------------------------------------------ code identity
    def code_identity(self, running_version=None):
        try: want = re.search(r'VERSION = "([0-9A-Za-z.\-]+)"', (AU / "registry.py").read_text(encoding="utf-8")).group(1)
        except (OSError, AttributeError): want = None
        if running_version and want and running_version != want: return False, "versão em execução %s ≠ disco %s" % (running_version, want)
        p = self.find("gateway")
        if p:
            newest = max((f.stat().st_mtime for f in AU.glob("*.py")), default=0)
            if newest > p.create_time() + 2: return False, "ficheiros do gateway alterados depois de arrancar: reinicie a Aurora para o código em disco ficar ativo"
        return True, "versão %s; código em disco = em execução" % (running_version or want)

    # ------------------------------------------------------------------ lifecycle
    def _tail(self, cid, n=12):
        try: return " | ".join(Path(self.spec(cid)["log"]).read_text(errors="ignore").strip().splitlines()[-n:])[-600:]
        except Exception: return ""

    async def start(self, cid, by="dashboard", with_deps=True):
        if cid == "tunnel": return await self.tunnel.start()
        async with self.locks[cid]:
            s = self.st[cid]
            if cid == "gateway" and not self.cfg["maintenance"]: self.maintenance_file(False)          # clear a drain flag left by an earlier stop/crash
            if with_deps:
                for d in DEPS[cid]:
                    if self.st[d]["state"] != "ONLINE": await self.start(d, by, True)
            if self.find(cid):
                ok, d = await self.health(cid); lvl = self.probes[cid]["level"]
                if ok: s["desired"] = True; self.save_state(); return {"already_running": True}
                if lvl == "dep": s["desired"] = True; self.save_state(); return {"already_running": True, "degraded": d}          # alive and answering: starting a second copy would only create a duplicate
                # process alive but no functional HTTP server yet: WAIT for it (never spawn a duplicate, never kill a process we did not start)
                self.set_busy(cid, "STARTING")
                try:
                    t0 = time.time(); lim = self.cfg.get("wait_unresponsive_s") or (120 if cid in ("ollama", "worker") else 60)
                    while time.time() - t0 < lim:
                        await asyncio.sleep(2); ok, d = await self.health(cid)
                        if ok or self.probes[cid]["level"] == "dep": s["desired"] = True; self.save_state(); return {"already_running": True, "waited_s": int(time.time() - t0)}
                        if not self.find(cid): break
                finally: self.set_busy(cid, None)
                pid = (self.find(cid) or type("x", (), {"pid": "?"})).pid
                s["last_error"] = "%s: processo %s ativo na porta %d mas sem servidor HTTP funcional (%s). Não foi iniciado outro processo nem este foi terminado%s." % (LABEL[cid], pid, self.ports[cid], d, " — se é o Ollama, confirme a app Ollama (bandeja)" if cid == "ollama" else "")
                self.log("start_unresponsive", cid, False, s["last_error"], by); raise OpError(s["last_error"])
            fo = self.foreign_on_port(cid)
            if fo: s["last_error"] = "Porta %d ocupada por %s (pid %d). Não foi tocado." % (self.ports[cid], fo["name"], fo["pid"]); self.log("start_blocked", cid, False, s["last_error"], by); raise OpError(s["last_error"])
            sp = self.spec(cid); exe = Path(sp["cmd"][0])
            if cid in self.REQ and exe.exists():
                miss = self.missing(exe, self.REQ[cid])
                if miss is None or miss:
                    s["last_error"] = "Dependências em falta em %s: %s. Instale com: \"%s\" -m pip install %s" % (exe, ", ".join(miss) if miss else "interpretador não executa", exe, " ".join(miss or self.REQ[cid])); self.log("start_blocked", cid, False, s["last_error"], by); raise OpError(s["last_error"])
            if not exe.exists() and not shutil.which(str(exe)):
                s["last_error"] = "Interpretador/executável não encontrado: %s" % exe; self.log("start_failed", cid, False, s["last_error"], by); raise OpError(s["last_error"])
            self.set_busy(cid, "STARTING"); s["last_error"] = ""
            try:
                rec = await asyncio.to_thread(procs.spawn, sp["cmd"], sp["env"], sp["cwd"], sp["log"], sp["marker"]); s["rec"] = rec; s["adopted"] = False
                t0 = time.time(); up = False; note = ""; lim = {"worker": 120, "ollama": 90}.get(cid, 60); died = None
                while time.time() - t0 < lim:
                    await asyncio.sleep(1)
                    if not procs.proc_of(rec): died = procs.exit_code(rec["pid"]); break
                    if await asyncio.to_thread(procs.listeners, sp["port"]):
                        ok, d = await self.health(cid)
                        if ok or self.probes[cid]["level"] == "dep": up = True; note = "" if ok else d; break          # HTTP server answering = started; a missing dependency is DEGRADED, not a failed start
                bad = [l for l in procs.listeners(sp["port"]) if l["addr"] not in procs.LOOP]
                if up and not bad: s["desired"] = True; s["circuit"] = False; self.save_state(); self.log("start", cid, True, "pid %d%s" % (rec["pid"], (" · " + note) if note else ""), by); return {"started": True, "pid": rec["pid"], **({"degraded": note} if note else {})}
                p = procs.proc_of(rec)
                if p: await asyncio.to_thread(procs.terminate, p, 8)
                why = "o processo terminou sozinho (código de saída %s)" % died if died is not None or not procs.proc_of(rec) else ("a porta %d nunca abriu" % sp["port"] if not procs.listeners(sp["port"]) else "a porta abriu mas o servidor HTTP não respondeu (%s)" % self.probes.get(cid, {}).get("detail", "?"))
                s["last_error"] = ("Escuta fora de localhost; arranque abortado. " if bad else "Arranque falhado: %s. " % why) + (self._tail(cid) or "ver Logs"); s["rec"] = None; self.save_state()
                self.log("start_failed", cid, False, s["last_error"], by); raise OpError(s["last_error"])
            finally: self.set_busy(cid, None)

    async def stop(self, cid, by="dashboard", drain=True):
        if cid == "tunnel": return {"stopped": await self.tunnel.stop()}
        async with self.locks[cid]:
            s = self.st[cid]; s["desired"] = False; p = self.find(cid)
            if not p: s["rec"] = None; self.save_state(); return {"already_stopped": True}
            if cid == "ollama" and not self.cfg["ollama"]["stop_with_aurora"] and by == "aurora": return {"skipped": "Ollama mantido (configuração)"}
            self.set_busy(cid, "STOPPING")
            try:
                if cid == "gateway" and drain: await self.drain(by)
                extra = {}
                if cid == "ollama":
                    await self.unload_models(); ap = await asyncio.to_thread(self.ollama_apps)
                    names = []
                    for q in ap:
                        try: names.append("%s (pid %d)" % (q.name(), q.pid))
                        except psutil.Error: pass
                    if ap:        # the Ollama tray app respawns `ollama serve` as soon as it dies: close it first or it "comes back by itself"
                        for q in ap: await asyncio.to_thread(procs.terminate, q, 8)
                        extra["respawner_stopped"] = names; self.log("ollama_app_closed", cid, True, "app Ollama (bandeja) fechada para não reiniciar o servidor: %s" % extra["respawner_stopped"], by)
                ok = await asyncio.to_thread(procs.terminate, p, 15)
                t0 = time.time()
                while time.time() - t0 < 15 and procs.listeners(self.ports[cid]): await asyncio.sleep(0.5)
                s["rec"] = None; s["adopted"] = False; self.save_state(); left = [l["pid"] for l in procs.listeners(self.ports[cid])]
                if left: s["last_error"] = "%s: a porta %d continua ocupada (pid %s) depois de parar" % (LABEL[cid], self.ports[cid], left); self.log("stop_incomplete", cid, False, s["last_error"], by)
                self.log("stop", cid, ok and not left, "", by); return {"stopped": ok and not left, **extra, **({"port_still_used_by": left} if left else {})}
            finally:
                self.set_busy(cid, None)
                if cid == "gateway" and drain and not self.cfg["maintenance"]: self.maintenance_file(False)        # the drain flag belongs to the stop that wrote it: never leave a stopped-then-restarted gateway answering 503

    @staticmethod
    def ollama_apps():
        """Ollama desktop/tray app processes (they respawn the server). Never matches `ollama.exe serve` itself."""
        out = []
        for q in psutil.process_iter(["name"]):
            n = (q.info["name"] or "").lower()
            if n.startswith("ollama app") or n.startswith("ollama-app") or n == "ollama_app.exe": out.append(q)
        return out

    async def restart(self, cid, by="dashboard"):
        self.set_busy(cid, "RESTARTING")
        try:
            self.busy.pop(cid, None); await self.stop(cid, by); await self.start(cid, by)
        finally: self.set_busy(cid, None)
        return {"restarted": True}

    # ------------------------------------------------------------------ Aurora (whole stack)
    def maintenance_file(self, on, message=""):
        d = DATA / "control"; d.mkdir(parents=True, exist_ok=True); procs.write_json(d / "maintenance.json", {"on": bool(on), "message": message, "ts": int(time.time())})

    def gw_load(self):
        hb = procs.read_json(DATA / "gateway.json", {})
        if time.time() - hb.get("ts", 0) > 8: return {"fresh": False, "inflight": 0, "tasks": 0}
        ln = hb.get("lane") or {}; return {"fresh": True, "inflight": sum((hb.get("inflight") or {}).values()), "tasks": hb.get("tasks") or 0, "active": ln.get("active", 0), "waiting": ln.get("waiting", 0)}

    async def drain(self, by="dashboard"):
        """Block new client requests (maintenance), then wait for running requests/tasks to finish (up to drain_timeout_s)."""
        self.maintenance_file(True, "Aurora a encerrar de forma controlada; tente novamente em breve.")
        before = self.gw_load(); t0 = time.time(); self.log("drain_start", "gateway", True, "em curso: pedidos %s, tarefas %s" % (before["inflight"], before["tasks"]), by)
        while time.time() - t0 < self.cfg["drain_timeout_s"]:
            await asyncio.sleep(1); g = self.gw_load()
            if not g["fresh"] or (g["inflight"] + g["tasks"] + g.get("active", 0) + g.get("waiting", 0)) == 0: self.log("drain_done", "gateway", True, "%ds" % (time.time() - t0), by); return {"drained": True, "waited_s": int(time.time() - t0)}
        g = self.gw_load(); self.log("drain_timeout", "gateway", False, "interrompidos: pedidos %s, tarefas %s" % (g["inflight"], g["tasks"]), by); return {"drained": False, "interrupted": g["inflight"] + g["tasks"]}

    async def unload_models(self):
        """Free VRAM/RAM: ask Ollama to unload every loaded model (keep_alive=0). Never deletes models."""
        n = 0
        try:
            async with httpx.AsyncClient(timeout=15) as c:
                ps = await c.get("http://127.0.0.1:%d/api/ps" % self.ports["ollama"])
                for m in (ps.json().get("models") or []) if ps.status_code == 200 else []:
                    await c.post("http://127.0.0.1:%d/api/generate" % self.ports["ollama"], json={"model": m["name"], "keep_alive": 0}); n += 1
        except Exception: pass
        self.log("models_unloaded", "ollama", True, "%d modelo(s)" % n); return n

    async def start_aurora(self, by="dashboard", external=False):
        async with self.locks["aurora"]:
            res = {}
            for cid in ORDER:
                try: res[cid] = await self.start(cid, by, with_deps=False)
                except OpError as e:
                    res[cid] = {"error": str(e)}
                    if cid in ("core", "worker", "ollama") and cid != "ollama": break
            if not self.cfg["maintenance"]: self.maintenance_file(False)
            if (external or self.cfg["tunnel"]["with_aurora"] or self.cfg["startup_mode"] == "server" and self.cfg["runtime_mode"] == "server") and self.cfg["runtime_mode"] == "server":
                try: res["tunnel"] = await self.tunnel.start() if not (await asyncio.to_thread(self.tunnel.find)) else {"already_running": True}
                except TunnelError as e: res["tunnel"] = {"error": str(e)}
            self.log("aurora_start", "", all("error" not in v for v in res.values()), json.dumps(res, default=str)[:250], by); return res

    async def stop_aurora(self, by="dashboard"):
        async with self.locks["aurora"]:
            res = {}; was = self.gw_load(); self.stopping_all = True
            try:
                if self.find("gateway"): res["drain"] = await self.drain(by)
                for cid in reversed(ORDER): res[cid] = await self.stop(cid, "aurora", drain=False)
                if not self.cfg["maintenance"]: self.maintenance_file(False)
            finally: self.stopping_all = False
            self.log("aurora_stop", "", True, json.dumps(res, default=str)[:250], by); return res

    async def legacy_report(self):
        """Read-only: what is running right now that the supervisor can adopt (components by marker on their port; cloudflared by target)."""
        await self.refresh(); rows = []
        for cid in ("ollama", "worker", "core", "gateway"):
            p = self.find(cid); rows.append({"id": cid, "port": self.ports[cid], "running": bool(p), "pid": p.pid if p else None, "adopted": self.st[cid]["adopted"], "foreign_on_port": self.foreign_on_port(cid)})
        tun = [{"pid": f["pid"], "target": f["target"], "ours": self.tunnel.is_ours(f)} for f in (await asyncio.to_thread(self.tunnel.find))]
        return {"components": rows, "cloudflared": tun}

    async def legacy_shutdown(self, by="dashboard", include_ollama=False):
        """Controlled shutdown of what the old scripts started: drain, Aurora engines in reverse order, then OUR cloudflared. Ollama only if asked. Never touches foreign processes."""
        res = {}
        if self.find("gateway") and not self.gw_load()["fresh"]: res["drain_note"] = "Gateway antigo sem sinal de vida do supervisor: não é possível ver pedidos em curso; a drenagem real só existe a partir do próximo arranque com o código novo."
        res["aurora"] = await self.stop_aurora(by)
        res["tunnel"] = {"stopped": await self.tunnel.stop()}; self.st["tunnel"]["desired"] = False; self.save_state()
        if include_ollama and self.find("ollama"): res["ollama"] = await self.stop("ollama", by)
        self.log("legacy_shutdown", "", True, json.dumps(res, default=str)[:250], by); res["after"] = await self.legacy_report(); return res

    async def restart_aurora(self, by="dashboard"):
        r1 = await self.stop_aurora(by); r2 = await self.start_aurora(by); return {"stop": r1, "start": r2}

    async def shutdown_all(self, by="dashboard"):
        r = await self.stop_aurora(by); await self.tunnel.stop(); self.set_awake(False); self.log("shutdown_all", "", True, "supervisor a terminar", by); return r

    # ------------------------------------------------------------------ modes / power
    def set_maintenance(self, on, message="", by="dashboard"):
        self.cfg["maintenance"] = bool(on); self.cfg["maintenance_message"] = message[:200]; self.save_cfg(); self.maintenance_file(on, message or "Aurora em manutenção; tente novamente em breve."); self.log("maintenance_%s" % ("on" if on else "off"), "gateway", True, "", by)

    async def set_runtime_mode(self, mode, by="dashboard"):
        if mode not in ("local", "server"): raise OpError("modo inválido")
        if mode == "local":
            self.cfg["runtime_mode"] = "local"; self.save_cfg()
            n = await self.tunnel.stop() if (await asyncio.to_thread(self.tunnel.find)) else 0; self.set_awake(False); self.log("mode_local", "", True, "túnel parado: %d" % n, by); return {"mode": "local", "tunnel_stopped": n}
        self.cfg["runtime_mode"] = "server"; self.save_cfg(); out = {"mode": "server"}
        if self.st["gateway"]["state"] in ("ONLINE", "MAINTENANCE") and not (await asyncio.to_thread(self.tunnel.find)):
            try: out["tunnel"] = await self.tunnel.start()
            except TunnelError as e: self.cfg["runtime_mode"] = "local"; self.save_cfg(); self.log("mode_server_blocked", "", False, str(e), by); raise OpError(str(e))
        self.set_awake(self.cfg["keep_awake"]); self.log("mode_server", "", True, "", by); return out

    def set_awake(self, on):
        """Prevent automatic sleep (SetThreadExecutionState) while in server mode; released when disabled. Never edits power plans."""
        if not NT: self._awake = object() if on else None; return
        if on and self._awake is None:
            import threading, ctypes
            stop = threading.Event()
            def run():
                ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)       # ES_CONTINUOUS | ES_SYSTEM_REQUIRED
                stop.wait(); ctypes.windll.kernel32.SetThreadExecutionState(0x80000000)       # back to normal
            t = threading.Thread(target=run, daemon=True); t.start(); self._awake = stop
        elif not on and self._awake is not None: self._awake.set(); self._awake = None

    # ------------------------------------------------------------------ watchdog
    async def watchdog_tick(self):
        await self.refresh()
        if self.stopping_all or self.busy: return
        pol = self.cfg["restart"]
        for cid in ORDER:
            s = self.st[cid]
            if not s["desired"] or not pol["auto_recover"] or s["circuit"]: continue
            down = s["state"] == "OFFLINE"; stuck = s["state"] == "DEGRADED" and s["fail_streak"] >= 8 and self.probes.get(cid, {}).get("level") in ("no_http", "closed")        # ~30 s without a healthy answer while the process is alive
            if not (down or stuck): continue
            now = time.time(); s["restarts"] = [t for t in s["restarts"] if now - t < pol["window_s"]]
            if len(s["restarts"]) >= pol["max"]:
                s["circuit"] = True; s["last_error"] = "%d reinícios automáticos em %d min: recuperação automática suspensa (use «Recuperar»)." % (pol["max"], pol["window_s"] // 60); self.log("circuit_open", cid, False, s["last_error"]); continue
            if s["restarts"] and now - s["restarts"][-1] < min(5 * 3 ** (len(s["restarts"]) - 1), 120): continue        # backoff 5s, 15s, 45s...
            s["restarts"].append(now); self.log("auto_recover", cid, True, "bloqueado" if stuck else "parado")
            try:
                if stuck:
                    p = self.find(cid)
                    if s["adopted"]: s["last_error"] = "%s adotado sem servidor HTTP funcional há ~30 s: não foi terminado (processo não iniciado pelo supervisor). Use Reiniciar." % LABEL[cid]; self.log("stuck_adopted", cid, False, s["last_error"]); continue
                    if p: await asyncio.to_thread(procs.terminate, p, 8)
                await self.start(cid, "watchdog", with_deps=False)
            except OpError as e: s["last_error"] = str(e)
        t = self.st["tunnel"]
        if t["desired"] and self.cfg["tunnel"]["auto_reconnect"] and not (await asyncio.to_thread(self.tunnel.find)) and not t["circuit"] and self.cfg["runtime_mode"] == "server" and self.st["gateway"]["state"] in ("ONLINE", "MAINTENANCE"):
            now = time.time(); t["restarts"] = [x for x in t["restarts"] if now - x < 600]
            if len(t["restarts"]) >= 4: t["circuit"] = True; t["last_error"] = "reconexão automática suspensa após 4 falhas"; self.log("circuit_open", "tunnel", False, t["last_error"])
            elif not t["restarts"] or now - t["restarts"][-1] > 20:
                t["restarts"].append(now); self.log("tunnel_reconnect", "tunnel", True, "o endereço temporário pode mudar")
                try: await self.tunnel.start()
                except TunnelError as e: t["last_error"] = str(e)

    def recover(self, cid):
        s = self.st[cid]; s["circuit"] = False; s["restarts"] = []; s["last_error"] = ""; s["fail_streak"] = 0; self.log("recover_reset", cid, True)

    async def _probe_loop(self, cid):
        """One independent loop per component: a slow service delays only its own measurement, never the others, and probes of one component never overlap."""
        every = {"ollama": 4, "core": 4, "worker": 6, "gateway": 2}[cid]
        while True:
            try:
                if self.found.get(cid): await self.health(cid)
                ready = (self.pc.get(cid) or {}).get("ok")
                await asyncio.sleep(every if ready else min(every, 2))
            except Exception as e: self.log("probe_error", cid, False, repr(e)[:160]); await asyncio.sleep(5)

    async def _tunnel_loop(self):
        while True:
            try:
                await self._tunnel_poll()
            except Exception: pass
            await asyncio.sleep(4)

    def start_monitors(self):
        """Background mode: probing is decoupled from the dashboard and from the watchdog. Called once by the service at startup."""
        self.bg = True; self._mon = [asyncio.ensure_future(self._probe_loop(c)) for c in ORDER] + [asyncio.ensure_future(self._tunnel_loop())]

    async def run_forever(self):
        while True:
            try: await self.watchdog_tick()
            except Exception as e: self.log("watchdog_error", "", False, repr(e)[:200])
            await asyncio.sleep(2 if self.bg else 4)

    # ------------------------------------------------------------------ boot policy
    async def boot(self):
        """After the supervisor starts: re-adopt running components; then apply the startup mode."""
        await self.refresh(); m = self.cfg["startup_mode"]; self.log("supervisor_start", "", True, "modo de arranque: %s" % m)
        if m in ("auto", "server"):
            r = await self.start_aurora("boot")
            if m == "server":
                self.cfg["runtime_mode"] = "server"; self.save_cfg()
                try:
                    if not (await asyncio.to_thread(self.tunnel.find)): await self.tunnel.start()
                    self.set_awake(self.cfg["keep_awake"])
                except TunnelError as e: self.cfg["runtime_mode"] = "local"; self.save_cfg(); self.log("server_mode_blocked", "", False, str(e))
