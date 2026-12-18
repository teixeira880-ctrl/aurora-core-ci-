"""Aurora supervisor service: always-on, loopback-only (127.0.0.1:8090). Serves the ORIGINAL dashboard + the admin API, and the control API.
Runs without any Aurora engine. Control actions are a fixed whitelist: no arbitrary command ever comes from the browser."""
import asyncio, hmac, json, os, re, subprocess, sys, time
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from . import procs, secrets_store as sec
from .manager import Manager, OpError, ROOT, DATA, LOGS
from .backups import Backups
from .tunnel import TunnelError

M = Manager(); B = Backups(M)
os.environ.update(AUA_PROXY_CORE_PORT=str(M.ports["core"]), AUA_GATEWAY_PORT=str(M.ports["gateway"]), AUA_WORKER_PORT=str(M.ports["worker"]), AUA_OLLAMA_PORT=str(M.ports["ollama"]))
from server import admin_api                                                   # noqa: E402  (after ROOT on sys.path via manager)
app = FastAPI(title="Aurora Supervisor", docs_url=None, redoc_url=None, openapi_url=None)
REDACT = re.compile(r"(chavedatuaaurora_[A-Za-z0-9_\-]{4})[A-Za-z0-9_\-]+|(cpk_[A-Za-z0-9]{4})[A-Za-z0-9]+|(Bearer\s+)[A-Za-z0-9._\-]{8,}|(TUNNEL_TOKEN=)\S+|(eyJ[A-Za-z0-9_\-]{20,})")
LOGFILES = {"core": "core.out", "gateway": "gateway.out", "worker": "worker.out", "ollama": "ollama.out", "tunnel": "tunnel.out", "supervisor": "supervisor.out", "tray": "tray.out"}
ACTIONS = {}


def action(name, confirm=False):
    def d(f): ACTIONS[name] = (f, confirm); return f
    return d


def _redact(s): return REDACT.sub(lambda m: (m.group(1) or m.group(2) or m.group(3) or m.group(4) or "") + "…[oculto]", s)


# ---------------------------------------------------------------- actions (whitelist)
@action("aurora.start")
async def _(a): return await M.start_aurora(a["by"])
@action("aurora.stop", True)
async def _(a): return await M.stop_aurora(a["by"])
@action("aurora.restart", True)
async def _(a): return await M.restart_aurora(a["by"])
@action("services.start_all")
async def _(a): return await M.start_aurora(a["by"])
@action("services.stop_all", True)
async def _(a): return await M.stop_aurora(a["by"])
@action("service.start")
async def _(a): return await M.start(_cid(a), a["by"])
@action("service.stop", True)
async def _(a): return await M.stop(_cid(a), a["by"])
@action("service.restart", True)
async def _(a): return await M.restart(_cid(a), a["by"])
@action("service.recover")
async def _(a): M.recover(_cid(a)); return {"reset": True}
@action("tunnel.start")
async def _(a): M.st["tunnel"]["desired"] = True; M.save_state(); M.st["tunnel"]["circuit"] = False; return await M.tunnel.start()
@action("external.on")
async def _(a):
    """«Ativar acesso externo»: starts the stepwise procedure in the background and returns at once; the dashboard follows it via /control/status → tunnel_job."""
    j = M.tunnel.job()
    if j and j["state"] == "running": return {"started": False, "running": True}
    asyncio.ensure_future(M.tunnel.activate(a["by"])); await asyncio.sleep(0.05); return {"started": True}
@action("external.off", True)
async def _(a): return await M.set_runtime_mode("local", a["by"])
@action("tunnel.stop", True)
async def _(a): M.st["tunnel"]["desired"] = False; M.save_state(); return {"stopped": await M.tunnel.stop()}
@action("tunnel.restart", True)
async def _(a): await M.tunnel.stop(); M.st["tunnel"]["desired"] = True; M.save_state(); return await M.tunnel.start()
@action("tunnel.adopt")
async def _(a):
    ok, checks = await M.tunnel.preflight(for_adoption=True)
    if not ok: raise OpError("verificações de segurança falharam: " + "; ".join(c["name"] for c in checks if c["critical"] and not c["ok"]))
    M.st["tunnel"]["desired"] = True; M.save_state(); M.log("tunnel_adopt", "tunnel", True, "adotado sem reiniciar", a["by"]); return {"adopted": True, "checks": checks}
@action("tunnel.info")
async def _(a):
    found = await asyncio.to_thread(M.tunnel.find)
    return {"find": [{"pid": f["pid"], "target": f["target"], "ours": M.tunnel.is_ours(f)} for f in found],
            "info": await M.tunnel.info(found) if found else None}
@action("legacy.report")
async def _(a): return await M.legacy_report()
@action("legacy.shutdown", True)
async def _(a): return await M.legacy_shutdown(a["by"], include_ollama=a.get("ollama") is True)
@action("mode.local")
async def _(a): return await M.set_runtime_mode("local", a["by"])
@action("mode.server")
async def _(a): return await M.set_runtime_mode("server", a["by"])
@action("maintenance.on")
async def _(a): M.set_maintenance(True, a.get("message", ""), a["by"]); return {"maintenance": True}
@action("maintenance.off")
async def _(a): M.set_maintenance(False, "", a["by"]); return {"maintenance": False}
@action("backup.create")
async def _(a): return await asyncio.to_thread(B.create, a.get("label", "manual"), a["by"])
@action("backup.restore", True)
async def _(a):
    try: return await asyncio.to_thread(B.restore, a["name"], a["by"])
    except ValueError as e: raise OpError(str(e))
@action("supervisor.shutdown", True)
async def _(a):
    r = await M.shutdown_all(a["by"]); asyncio.get_event_loop().call_later(1.5, lambda: os._exit(0)); return r


def _cid(a):
    c = a.get("id")
    if c not in ("ollama", "worker", "core", "gateway", "tunnel"): raise OpError("componente inválido")
    return c


# ---------------------------------------------------------------- jobs (diagnostics / tests): fixed commands only
async def _job(name, fn):
    j = M.jobs.get(name)
    if j and j["state"] == "running": raise OpError("«%s» já está a correr" % name)
    M.jobs[name] = {"state": "running", "started": int(time.time()), "output": "", "ok": None}
    async def run():
        try: ok, out = await fn()
        except Exception as e: ok, out = False, repr(e)
        M.jobs[name].update(state="done", ok=ok, output=_redact(out)[-6000:], ended=int(time.time())); M.log("job_" + name, "", ok, out[-120:])
        try: (ROOT / "reports").mkdir(exist_ok=True); (ROOT / "reports" / ("%s-%s.txt" % (name, time.strftime("%Y%m%d-%H%M%S")))).write_text(_redact(out), encoding="utf-8")
        except OSError: pass
    asyncio.create_task(run()); return {"started": name}


async def diag():
    snap = await M.refresh(); L = []; ok = True
    for c in snap["components"]:
        good = c["state"] in ("ONLINE", "MAINTENANCE") or (c["state"] == "OFFLINE" and not c["desired"]); ok &= good; L.append("%-10s %-12s %s %s" % (c["id"], c["state"], c["detail"], c["error"]))
    for cid in ("core", "gateway", "worker", "ollama"):
        fo = M.foreign_on_port(cid)
        if fo: ok = False; L.append("CONFLITO porta %d: %s (pid %d)" % (M.ports[cid], fo["name"], fo["pid"]))
    bad = [l for p in M.ports.values() for l in procs.listeners(p) if l["addr"] not in procs.LOOP]; ok &= not bad
    L.append("escuta fora de localhost: %s" % (bad or "nenhuma")); L.append("credenciais internas: %s" % ("presentes" if sec.get("core_key") else "ainda não criadas"))
    L.append("admin configurado: %s" % M.admin_configured()); ci = M.code_identity(); L.append("código: %s" % ci[1]); ok &= ci[0]
    return ok, "\n".join(L)


async def run_tests():
    py = M.pythons()["venv"]; env = {**os.environ, "AURORA_API_KEY": M.core_key(), "AUA_CORE_KEY": M.core_key(),
                                      "AUA_DATA": str(DATA), "AUA_LOGS": str(LOGS), "PYTHONIOENCODING": "utf-8"}
    p = await asyncio.create_subprocess_exec(py, "-B", str(ROOT / "aurora_unified" / "control.py"), "test", cwd=str(ROOT), env=env, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, **({"creationflags": 0x08000000} if os.name == "nt" else {}))
    try:
        out = (await asyncio.wait_for(p.communicate(), 900))[0].decode("utf-8", "replace")
    except asyncio.TimeoutError:
        if p.returncode is None:
            p.kill()
            await asyncio.wait_for(p.communicate(), 10)
        return False, "O processo de testes ultrapassou 900 s e foi terminado."
    return p.returncode == 0, out


@app.on_event("startup")
async def _start():
    LOGS.mkdir(parents=True, exist_ok=True); M.start_monitors(); asyncio.create_task(M.boot()); asyncio.create_task(M.run_forever()); asyncio.create_task(B.auto_loop())


@app.on_event("shutdown")
async def _close_probe_client():
    if M._http_client is not None:
        await M._http_client.aclose()


# ---------------------------------------------------------------- HTTP
def _guard(request, mutate=False): return admin_api.guard(request, mutate=mutate)
def _local_token(): return sec.ensure("local_token", 24)


@app.get("/health")
async def health(): return {"ok": True, "service": "aurora-supervisor", "uptime_s": int(time.time() - M.started)}


@app.get("/")
async def index():
    p = ROOT / "dashboard" / "index.html"
    return FileResponse(p, headers={"Cache-Control": "no-store"}) if p.exists() else JSONResponse({"error": "dashboard em falta"}, 500)


@app.get("/logo.png")
@app.get("/favicon.ico")
async def _icon():
    for n in ("logo.png", "aurora.ico"):
        p = ROOT / "dashboard" / n
        if p.exists(): return FileResponse(p)
    raise HTTPException(404)


@app.get("/admin/api/control/status")
async def status(request: Request, fresh: int = 0):
    _guard(request)
    if fresh and time.time() - M.fresh_t > 0.5: M.fresh_t = time.time(); await M.refresh(fresh=True)         # explicit «atualizar agora» (rate-limited); normal polling NEVER probes
    s = M.cached_snapshot(); s["tunnel_info"] = M.tinfo; s["load"] = M.gw_load(); s["jobs"] = {k: {x: v[x] for x in ("state", "ok", "started")} for k, v in M.jobs.items() if k != "tunnel_activate"}; s["tunnel_job"] = M.jobs.get("tunnel_activate"); return s


@app.post("/admin/api/control/action")
async def act(request: Request):
    _guard(request, True); b = await request.json(); name = str(b.get("action", ""))
    if name not in ACTIONS: raise HTTPException(400, "ação desconhecida")
    fn, conf = ACTIONS[name]
    if conf and b.get("confirm") is not True: raise HTTPException(409, "confirmação necessária")
    b["by"] = "dashboard"
    try: r = await fn(b)
    except (OpError, TunnelError) as e: raise HTTPException(409, str(e))
    asyncio.ensure_future(M.refresh())                                                           # state visible at once after an action (cheap: cache only)
    return {"ok": True, "result": r}


@app.get("/admin/api/control/history")
async def hist(request: Request): _guard(request); return {"rows": M.history(150)}


@app.get("/admin/api/control/config")
async def cfg(request: Request): _guard(request); return {"config": M.cfg}


@app.patch("/admin/api/control/config")
async def cfg_set(request: Request):
    _guard(request, True); b = await request.json(); c = M.cfg
    def pick(dst, src, spec):
        for k, t in spec.items():
            if k in src:
                v = src[k]
                if t is bool and isinstance(v, bool) or t is int and isinstance(v, int) and not isinstance(v, bool) or t is str and isinstance(v, str): dst[k] = v
                else: raise HTTPException(400, "valor inválido: " + k)
    if "startup_mode" in b:
        if b["startup_mode"] not in ("manual", "auto", "server"): raise HTTPException(400, "modo inválido")
        c["startup_mode"] = b["startup_mode"]
    pick(c, b, {"keep_awake": bool}); pick(c, b, {"drain_timeout_s": int})
    pick(c["tunnel"], b.get("tunnel") or {}, {"auto_reconnect": bool, "with_aurora": bool, "mode": str, "named_hostname": str})
    pick(c["restart"], b.get("restart") or {}, {"auto_recover": bool, "max": int, "window_s": int}); pick(c["backups"], b.get("backups") or {}, {"auto": bool, "interval_h": int, "keep": int}); pick(c["ollama"], b.get("ollama") or {}, {"stop_with_aurora": bool})
    if c["tunnel"]["mode"] not in ("quick", "named"): raise HTTPException(400, "modo de túnel inválido")
    c["drain_timeout_s"] = max(5, min(600, c["drain_timeout_s"])); M.save_cfg(); M.set_awake(c["keep_awake"] and c["runtime_mode"] == "server"); M.log("config", "", True, "alterada", "dashboard"); return {"config": c}


@app.get("/admin/api/control/logs/{name}")
async def logs(name: str, request: Request, n: int = 200):
    _guard(request)
    if name not in LOGFILES: raise HTTPException(404)
    p = LOGS / LOGFILES[name]
    try: t = "\n".join(p.read_text(encoding="utf-8", errors="replace").splitlines()[-max(10, min(n, 1000)):])
    except OSError: t = ""
    return {"name": name, "text": _redact(t)}


@app.get("/admin/api/control/tunnel")
async def tun(request: Request):
    """Cached view (never probes in the request): info comes from the background poll, the security checks from their 60 s cache (refreshed in the background), the external test from the last «Testar ligação»."""
    _guard(request); T = M.tunnel; pf = getattr(T, "_pf", None)
    if (not pf or time.time() - pf[0] > 60) and not T._pf_busy and M.st["gateway"]["state"] in ("ONLINE", "MAINTENANCE"):
        T._pf_busy = True
        async def bg():
            try: await T.preflight(for_adoption=bool((await asyncio.to_thread(T.find))))
            finally: T._pf_busy = False
        asyncio.ensure_future(bg())
    inf = M.tinfo or {"running": bool((await asyncio.to_thread(T.find))), "external_url": None, "warnings": []}
    return {"info": inf, "preflight_ok": pf[2] if pf else None, "checks": pf[3] if pf else [], "preflight_age_s": int(time.time() - pf[0]) if pf else None, "external_check": T.ext, "mode": M.cfg["tunnel"]["mode"],
            "base_url": (inf["external_url"] + "/v1") if inf.get("external_url") else None, "job": M.jobs.get("tunnel_activate"), "runtime_mode": M.cfg["runtime_mode"], "cloudflared_found": bool(await asyncio.to_thread(T.exe))}


@app.post("/admin/api/control/tunnel/test")
async def tun_test(request: Request):
    _guard(request, True); return await M.tunnel.check_external()


@app.post("/admin/api/control/job")
async def job(request: Request):
    _guard(request, True); b = await request.json(); n = b.get("job")
    if n not in ("diagnostico", "testes"): raise HTTPException(400, "job desconhecido")
    try: return await _job(n, diag if n == "diagnostico" else run_tests)
    except OpError as e: raise HTTPException(409, str(e))


@app.get("/admin/api/control/job/{name}")
async def job_get(name: str, request: Request): _guard(request); return M.jobs.get(name) or {"state": "none"}


@app.get("/admin/api/control/reports")
async def reports(request: Request):
    _guard(request); d = ROOT / "reports"; return {"rows": [{"name": p.name, "bytes": p.stat().st_size, "when": time.strftime("%Y-%m-%d %H:%M", time.localtime(p.stat().st_mtime))} for p in sorted(d.glob("*.txt"), reverse=True)[:40]] if d.exists() else []}


@app.get("/admin/api/control/reports/{name}")
async def report(name: str, request: Request):
    _guard(request); p = ROOT / "reports" / Path(name).name
    if not p.is_file(): raise HTTPException(404)
    return {"name": p.name, "text": _redact(p.read_text(encoding="utf-8", errors="replace"))[-20000:]}


@app.get("/admin/api/control/backups")
async def backups(request: Request): _guard(request); return {"rows": B.list(), "auto": M.cfg["backups"], "protected_by": "dpapi" if os.name == "nt" else "nenhuma (apenas testes Linux)"}


@app.post("/admin/api/control/backups/verify")
async def bverify(request: Request): _guard(request, True); b = await request.json(); return await asyncio.to_thread(B.verify, b.get("name", ""))


@app.get("/admin/api/control/export-config")
async def exportc(request: Request): _guard(request); return B.export_config()


@app.get("/admin/api/control/startup")
async def startup_info(request: Request):
    _guard(request); st = {"installed": (ROOT / "ops" / "install_manifest.json").exists()}; st["manifest"] = procs.read_json(ROOT / "ops" / "install_manifest.json", {}); return st


# ---- local tray channel: authenticated by a per-machine secret held in Credential Manager (no browser session needed)
@app.post("/local/action")
async def local_action(request: Request):
    peer = request.client.host if request.client else ""
    if peer not in admin_api.LOCAL_PEERS or any(h in request.headers for h in admin_api.PROXY_HEADERS): raise HTTPException(403)
    if not hmac.compare_digest(request.headers.get("x-aurora-local", ""), _local_token()): raise HTTPException(403)
    b = await request.json(); name = str(b.get("action", ""))
    if name == "status": s = await M.refresh(); return {"components": [{k: c[k] for k in ("id", "label", "state")} for c in s["components"]], "mode": s["mode"]}
    if name not in ACTIONS: raise HTTPException(400)
    fn, conf = ACTIONS[name]; b["by"] = "tray"
    try: return {"ok": True, "result": await fn(b)}
    except (OpError, TunnelError) as e: raise HTTPException(409, str(e))


app.include_router(admin_api.routes(M.core_key(), lambda: {"version": "supervisor", "started_at": int(M.started), "uptime_s": int(time.time() - M.started)}))


def main():
    import uvicorn
    LOGS.mkdir(parents=True, exist_ok=True)
    if os.name == "nt" and getattr(sys, "frozen", False) is False:                                              # launched detached (stdio = NUL): keep a log so crashes are never silent
        sys.stdout = sys.stderr = open(LOGS / "supervisor.out", "a", buffering=1, encoding="utf-8")
    uvicorn.run(app, host="127.0.0.1", port=M.ports["dashboard"], log_level="warning")


if __name__ == "__main__": main()
