"""Aurora administration layer for the EXISTING dashboard (http://127.0.0.1:8000).
Lives in the core, never in the tunnelled gateway. Local only: loopback peer + loopback Host + no proxy/tunnel headers,
administrative session (the existing core key, nothing new to store), CSRF token + Origin validation on every change.
Reuses the single Unified key store (keys.json) and usage ledger; the gateway enforces what is stored here (next request)."""
import asyncio, hmac, json, os, re, secrets, shutil, subprocess, sys, time
from pathlib import Path
import httpx, psutil
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse

BASE = Path(__file__).resolve().parent.parent
AU = BASE / "aurora_unified"
if str(AU) not in sys.path: sys.path.append(str(AU))        # appended: never shadows core modules
import aua_defs, keystore, usage, admin_auth               # noqa: E402

DATA = aua_defs.DATA
GW, OLLAMA, WORKER = "http://127.0.0.1:%s" % os.environ.get("AUA_GATEWAY_PORT", "8001"), "http://127.0.0.1:%s" % os.environ.get("AUA_OLLAMA_PORT", "11434"), ("127.0.0.1", int(os.environ.get("AUA_WORKER_PORT", "8002")))
PROXY_HEADERS = ("cf-connecting-ip", "cf-ray", "cf-visitor", "cf-ipcountry", "cf-warp-tag-id", "x-forwarded-for", "x-forwarded-host", "x-forwarded-proto",
                 "forwarded", "x-real-ip", "true-client-ip", "cdn-loop", "via")
LOCAL_PEERS = ("127.0.0.1", "::1", "::ffff:127.0.0.1")
LOCAL_NAMES = ("127.0.0.1", "localhost", "[::1]")
COOKIE = "aurora_admin"
SESSIONS, FAILS = {}, []
IDLE, ABS = int(os.environ.get("AUA_ADMIN_IDLE_S", 2 * 3600)), int(os.environ.get("AUA_ADMIN_ABS_S", 12 * 3600))     # env override only for tests
LAB_ALLOW = {("POST", "/v1/chat/completions"), ("POST", "/v1/calculations"), ("POST", "/v1/aurora/run"), ("POST", "/v1/documents/analyze"),
             ("POST", "/v1/images/analyze"), ("POST", "/v1/embeddings"), ("GET", "/v1/capabilities"), ("GET", "/v1/models")}
STORE = usage.Store(); _lab = {"key": None}


def _deny(code=403, msg="forbidden"): raise HTTPException(code, msg)


def _hostname(h):
    h = (h or "").lower()
    return h.split("]")[0] + "]" if h.startswith("[") else h.rsplit(":", 1)[0] if ":" in h else h


def _origin_ok(request):
    port = (request.scope.get("server") or (None, 8000))[1]
    ok = {"http://%s:%s" % (n, port) for n in LOCAL_NAMES}
    o = request.headers.get("origin")
    if o is None or o not in ok: return False
    sf = request.headers.get("sec-fetch-site")
    return sf in (None, "same-origin", "none")


def guard(request, mutate=False, auth=True):
    """Every admin request goes through here. Returns the session (or None when auth=False)."""
    peer = request.client.host if request.client else ""
    if peer not in LOCAL_PEERS: _deny()
    if _hostname(request.headers.get("host")) not in LOCAL_NAMES: _deny()
    if any(h in request.headers for h in PROXY_HEADERS): _deny()          # anything that came through a proxy / Cloudflare Tunnel
    if mutate and not _origin_ok(request): _deny(403, "origin not allowed")
    if not auth: return None
    now = time.time(); sid = request.cookies.get(COOKIE, "")
    for k in [k for k, v in SESSIONS.items() if now - v["last"] > IDLE or now - v["t0"] > ABS]: SESSIONS.pop(k, None)
    s = SESSIONS.get(sid)
    if not s: _deny(401, "admin authentication required")
    if mutate and not hmac.compare_digest(request.headers.get("x-csrf-token", ""), s["csrf"]): _deny(403, "csrf")
    s["last"] = now
    return s


def _audit(action, **meta):
    try:
        DATA.mkdir(parents=True, exist_ok=True)
        with open(DATA / "admin_audit.jsonl", "a", encoding="utf-8") as f: f.write(json.dumps({"t": int(time.time()), "action": action, **meta}) + "\n")
    except OSError: pass


def _heartbeat():
    try:
        hb = json.loads((DATA / "gateway.json").read_text(encoding="utf-8"))
        hb["alive"] = time.time() - hb.get("ts", 0) < 8
        return hb
    except (OSError, ValueError): return {"alive": False}


def _keymap(): return {k["id"]: k for k in keystore.list_keys()}


def _is_cp(k): return "construpilot" in ((k.get("client") or "") + " " + (k.get("label") or "")).lower()


def _expiry(v):
    if v in (None, "", 0): return None
    if isinstance(v, (int, float)): return int(v)
    try:
        import calendar, datetime
        d = datetime.datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        if d.tzinfo is None and len(str(v)) <= 10: d = d.replace(hour=23, minute=59, second=59)
        return calendar.timegm(d.utctimetuple()) if d.tzinfo is None else int(d.timestamp())
    except ValueError: raise HTTPException(400, "invalid expiry date")


async def _http(method, url, headers=None, body=None, timeout=10):
    async with httpx.AsyncClient(timeout=timeout, trust_env=False) as c:
        return await c.request(method, url, headers=headers, json=body)


_CACHE = {}


async def cached(key, ttl, fn, cold_wait=1.5, fallback=None):
    """Stale-while-revalidate with single flight: slow probes (Ollama, gateway, nvidia-smi) never run twice at once and never block a page.
    Fresh value -> returned at once; stale value -> returned at once and refreshed in the background; nothing yet -> wait at most `cold_wait` s, then `fallback`.
    The result carries `_age_s` (seconds since it was measured) and `_stale` so the dashboard can tell current data from old data."""
    e = _CACHE.setdefault(key, {"v": None, "t": 0.0, "task": None, "ms": None, "err": None}); now = time.time()

    async def run():
        t0 = time.perf_counter()
        try: e["v"], e["t"], e["err"] = await fn(), time.time(), None
        except Exception as x: e["err"] = type(x).__name__
        finally: e["ms"] = int((time.perf_counter() - t0) * 1000); e["task"] = None
    if not (e["v"] is not None and now - e["t"] < ttl) and e["task"] is None: e["t0"] = now; e["task"] = asyncio.ensure_future(run())
    if e["v"] is None and e["task"] is not None:
        try: await asyncio.wait_for(asyncio.shield(e["task"]), max(0.0, cold_wait - (now - e.get("t0", now))))      # the cold wait is shared: later callers don't wait on top of it
        except (asyncio.TimeoutError, Exception): pass
    if e["v"] is None: return dict(fallback or {}, _loading=True, _age_s=None, _stale=True, _error=e["err"])
    age = time.time() - e["t"]; v = e["v"]
    return dict(v, _age_s=round(age, 1), _stale=age > ttl * 2 + 1, _probe_ms=e["ms"], _loading=False)


async def _lab_key():
    if _lab["key"] and keystore.verify(_lab["key"]): return _lab["key"]
    for k in keystore.list_keys():                                     # plaintext is memory-only: a restart rotates the internal key
        if k.get("internal") and k["state"] != "revoked": keystore.revoke(k["id"], actor="admin")
    _lab["key"], _ = keystore.create("dashboard-lab", scopes=list(aua_defs.SCOPES), client="Dashboard (interno)", internal=True, rate_chat=60,
                                     max_conc=4, description="Chave interna da dashboard (laboratório); gerada em memória.", created_by="admin")
    return _lab["key"]


async def _gw(method, path, body=None, timeout=130):
    return await _http(method, GW + path, {"Authorization": "Bearer " + await _lab_key()}, body, timeout)


async def _port_up(host, port, t=1.0):
    try:
        _, w = await asyncio.wait_for(asyncio.open_connection(host, port), t); w.close(); return True
    except Exception: return False


def _integration(e, key, base, external):
    k = key or "<CHAVE_API>"; models = [m for m in (e.get("models") or aua_defs.MODELS) if m not in ("aurora-embed-m3", "aurora-vision")] or ["aurora-fast"]
    lim = lambda n, u="": ("ilimitado" if not e.get(n) else "%s%s" % (e[n], u))
    scopes = ", ".join(e.get("scopes") or [])
    L = ["# Aurora — configuração de integração (%s)" % (e.get("client") or e.get("label")), "",
         "URL base: %s%s" % (base, "" if external else "   (local; usar o endereço externo do túnel quando existir)"),
         "Modelos: " + ", ".join(models) + ("  | embeddings: aurora-embed-m3" if "embeddings" in (e.get("scopes") or []) else ""),
         "Motores autorizados: " + (", ".join(e.get("engines") or []) or "todos"),
         "Endpoints: POST /v1/chat/completions, /v1/responses, /v1/messages, /v1/embeddings, /v1/calculations, /v1/aurora/run, /v1/documents/analyze, /v1/images/analyze, /v1/files, /v1/tasks; GET /v1/models, /v1/capabilities",
         "Autenticação: cabeçalho HTTP  Authorization: Bearer <chave>",
         "Permissões: " + scopes,
         "Limites: %s pedidos/min; %s pedidos/dia; %s tokens/dia; %s tokens/mês; %s em simultâneo; validade %s" % (
             e.get("rate_chat"), lim("daily_requests"), lim("daily_tokens"), lim("monthly_tokens"), e.get("max_conc"),
             time.strftime("%Y-%m-%d", time.gmtime(e["expires_at"])) if e.get("expires_at") else "sem expiração"), "",
         "## Variáveis de ambiente", "AURORA_BASE_URL=%s" % base, "AURORA_API_KEY=%s" % k, "AURORA_MODEL=%s" % models[0], "",
         "## Python (openai)", "from openai import OpenAI", 'client = OpenAI(base_url="%s", api_key="%s")' % (base, k),
         'r = client.chat.completions.create(model="%s", messages=[{"role": "user", "content": "Olá"}])' % models[0], "print(r.choices[0].message.content)", "",
         "## TypeScript (openai)", 'import OpenAI from "openai";', 'const client = new OpenAI({ baseURL: "%s", apiKey: "%s" });' % (base, k),
         'const r = await client.chat.completions.create({ model: "%s", messages: [{ role: "user", content: "Olá" }] });' % models[0], "console.log(r.choices[0].message.content);", "",
         "## cURL", 'curl %s/chat/completions -H "Authorization: Bearer %s" -H "Content-Type: application/json" \\' % (base, k),
         '  -d \'{"model":"%s","messages":[{"role":"user","content":"Olá"}]}\'' % models[0]]
    L += ["", "## Limitações conhecidas", "- Respostas completas (sem streaming).", "- Com o acesso externo em modo temporário (Quick Tunnel) o URL muda sempre que o túnel é reiniciado: atualize o URL base nos clientes.",
          "- Os limites acima aplicam-se por chave; pedidos acima do limite recebem erro 429.", "", "## Segurança",
          "- Guarde a chave num gestor de segredos ou variável de ambiente; nunca em código público, páginas web ou repositórios.", "- Se suspeitar de exposição, rode ou revogue a chave na dashboard (efeito imediato)."]
    if not key: L += ["", "(A chave completa só é mostrada na criação; aqui usa-se o marcador <CHAVE_API>.)"]
    return "\n".join(L)


def _cloudflared():
    out = []
    for p in psutil.process_iter(["name", "cmdline", "pid"]):
        try:
            if "cloudflared" not in (p.info["name"] or "").lower(): continue
            c = p.info["cmdline"] or []; arg = lambda f: next((c[i + 1] for i, x in enumerate(c[:-1]) if x == f), None)
            out.append({"pid": p.info["pid"], "target": arg("--url"), "metrics": arg("--metrics"), "named": "run" in c or "--token" in c or "--hostname" in c})
        except (psutil.Error, OSError): pass
    return out


def routes(api_key, info):
    r = APIRouter(prefix="/admin/api")

    # ------------------------------------------------------------ session
    admin_auth.ensure_setup_code()                      # first run / recovery: one-time code in data/ADMIN_SETUP_CODE.txt (local disk only)

    def _throttle():
        now = time.time(); FAILS[:] = [t for t in FAILS if now - t < 300]
        if len(FAILS) >= 5: raise HTTPException(429, "demasiadas tentativas; aguarde alguns minutos", headers={"Retry-After": "300"})

    def _open_session(resp_extra=None):
        now = time.time(); sid, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(24); SESSIONS[sid] = {"csrf": csrf, "t0": now, "last": now}
        resp = JSONResponse({"ok": True, "csrf": csrf, **(resp_extra or {})})
        resp.set_cookie(COOKIE, sid, httponly=True, samesite="strict", path="/admin", max_age=ABS); return resp

    @r.post("/login")
    async def login(request: Request):
        guard(request, mutate=True, auth=False); _throttle()
        try: body = await request.json()
        except ValueError: body = {}
        body = body if isinstance(body, dict) else {}
        if admin_auth.configured():                       # credential #1: the administrative password. The core key is NOT accepted any more.
            ok = admin_auth.verify(body.get("password", ""))
        else:                                             # transitional (no password yet): legacy core key, only until the password is defined
            ok = hmac.compare_digest(str(body.get("key", "")).encode(), api_key.encode()) if body.get("key") else False
        if not ok: FAILS.append(time.time()); _audit("login_failed"); raise HTTPException(401, "credenciais inválidas")
        _audit("login"); return _open_session()

    @r.post("/setup")
    async def setup(request: Request):
        """Define (or, after `control.py admin reset`, replace) the administrative password. Needs the one-time code stored on this computer."""
        guard(request, mutate=True, auth=False); _throttle()
        try: body = await request.json()
        except ValueError: body = {}
        body = body if isinstance(body, dict) else {}
        err = admin_auth.check_policy(body.get("password"))
        if err: raise HTTPException(400, err)
        if not admin_auth.setup_with_code(body.get("code"), body.get("password")):
            FAILS.append(time.time()); _audit("setup_failed"); raise HTTPException(401, "código de configuração inválido")
        SESSIONS.clear(); _audit("admin_password_set"); return _open_session()

    @r.post("/password")
    async def change_password(request: Request):
        s = guard(request, mutate=True); _throttle(); b = await request.json(); b = b if isinstance(b, dict) else {}
        if not admin_auth.verify(b.get("current", "")): FAILS.append(time.time()); _audit("password_change_failed"); raise HTTPException(401, "palavra-passe atual incorreta")
        err = admin_auth.check_policy(b.get("new"))
        if err: raise HTTPException(400, err)
        admin_auth.set_password(b["new"]); keep = request.cookies.get(COOKIE, "")
        for k in [k for k in SESSIONS if k != keep]: SESSIONS.pop(k, None)           # every other session ends
        _audit("admin_password_changed"); return {"ok": True}

    @r.get("/session")
    async def session(request: Request):
        guard(request, auth=False)
        s = SESSIONS.get(request.cookies.get(COOKIE, ""))
        ok = bool(s) and time.time() - s["last"] <= IDLE and time.time() - s["t0"] <= ABS
        return {"authenticated": ok, "csrf": s["csrf"] if ok else None, "configured": admin_auth.configured(),
                "expires_in_s": int(min(IDLE - (time.time() - s["last"]), ABS - (time.time() - s["t0"]))) if ok else None}

    @r.post("/logout")
    async def logout(request: Request):
        guard(request, mutate=True, auth=False); SESSIONS.pop(request.cookies.get(COOKIE, ""), None); _audit("logout")
        resp = JSONResponse({"ok": True}); resp.delete_cookie(COOKIE, path="/admin"); return resp

    CORE_ALLOW = {("GET", "/health"), ("GET", "/v1/engines"), ("GET", "/v1/stats"), ("GET", "/v1/system"), ("POST", "/v1/chat/completions")}

    @r.post("/core")
    async def core_proxy(request: Request):
        """The ORIGINAL dashboard views call these 5 core endpoints; with a session they go through here (the browser never needs the core key)."""
        guard(request, mutate=True); b = await request.json(); m, p = str((b or {}).get("method", "GET")).upper(), str((b or {}).get("path", ""))
        if (m, p) not in CORE_ALLOW: raise HTTPException(403, "endpoint não permitido")
        port = int(os.environ.get("AUA_PROXY_CORE_PORT") or (request.scope.get("server") or (None, 8000))[1])
        try:
            async with httpx.AsyncClient(timeout=300) as c:
                rr = await c.request(m, "http://127.0.0.1:%s%s" % (port, p), headers={"Authorization": "Bearer " + api_key}, json=(b or {}).get("body") if m == "POST" else None)
        except httpx.HTTPError: raise HTTPException(502, "o núcleo Aurora está desligado")
        return JSONResponse(rr.json() if rr.headers.get("content-type", "").startswith("application/json") else {"raw": rr.text[:2000]}, status_code=rr.status_code)

    @r.get("/meta")
    async def meta(request: Request):
        guard(request)
        return {"scopes": aua_defs.SCOPES, "scope_labels": aua_defs.SCOPE_LABELS, "default_scopes": aua_defs.DEFAULT_SCOPES, "engines": aua_defs.ENGINES,
                "models": aua_defs.MODELS, "prefix": aua_defs.PREFIX, "defaults": keystore.DEFAULTS}

    # ------------------------------------------------------------ monitoring
    @r.get("/overview")
    async def overview(request: Request):
        guard(request); STORE.refresh(); hb = _heartbeat(); keys = keystore.list_keys()
        st = lambda s: sum(1 for k in keys if k["state"] == s)
        ol, wk = await asyncio.gather(_port_up("127.0.0.1", int(OLLAMA.rsplit(":", 1)[1])), _port_up(*WORKER))
        i = info()
        return {"official_version": i["version"], "core": {"up": True, "version": i["version"], "started_at": i["started_at"], "uptime_s": i["uptime_s"]},
                "gateway": {"up": hb["alive"], "version": hb.get("version"), "pid": hb.get("pid"), "started": hb.get("started"), "features": hb.get("features", []),
                            "enforces_limits": "limits_v1" in hb.get("features", [])},
                "worker": {"up": wk}, "ollama": {"up": ol}, "today": STORE.totals(days=1), "last_7d": STORE.totals(days=7), "per_minute": STORE.per_minute(60),
                "keys": {"active": st("active"), "suspended": st("suspended"), "revoked": st("revoked"), "expired": st("expired"), "total": len(keys)},
                "running": {"requests": hb.get("requests_running", []), "tasks": hb.get("tasks", [])}, "lane": hb.get("lane")}

    async def _resources():
        
        cpu = await asyncio.to_thread(psutil.cpu_percent, 0.3); vm = psutil.virtual_memory(); du = shutil.disk_usage(BASE)
        gpus, smi = [], shutil.which("nvidia-smi")
        if smi:
            try:
                o = await asyncio.to_thread(lambda: subprocess.run([smi, "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu", "--format=csv,noheader,nounits"],
                                                                   capture_output=True, text=True, timeout=5, check=True).stdout)
                for ln in o.strip().splitlines():
                    n, u, mu, mt, t = [x.strip() for x in ln.split(",")]
                    gpus.append({"name": n, "util_pct": float(u), "vram_used_mb": float(mu), "vram_total_mb": float(mt), "temp_c": float(t) if t.replace(".", "").isdigit() else None})
            except Exception: gpus = []
        loaded = []
        try:
            rr = await _http("GET", OLLAMA + "/api/ps", timeout=3)
            loaded = [{"name": m.get("name"), "size_mb": round(m.get("size", 0) / 1048576), "vram_mb": round(m.get("size_vram", 0) / 1048576), "expires_at": m.get("expires_at")} for m in rr.json().get("models", [])]
        except Exception: pass
        return {"cpu_pct": cpu, "cpu_cores": psutil.cpu_count(), "ram": {"used_gb": round(vm.used / 1024**3, 2), "total_gb": round(vm.total / 1024**3, 2), "pct": vm.percent},
                "disk": {"free_gb": round(du.free / 1024**3, 1), "total_gb": round(du.total / 1024**3, 1)},
                "gpu": {"available": bool(gpus), "devices": gpus, "source": "nvidia-smi" if gpus else ("nvidia-smi indisponível" if not smi else "sem leitura")}, "ollama_loaded": loaded,
                "ollama_vram_mb": sum(m["vram_mb"] for m in loaded)}


    @r.get("/resources")
    async def resources(request: Request):
        guard(request); return await cached("resources", 4, _resources, fallback={})

    async def _models():
        inst, act, err = [], [], None
        try:
            for m in (await _http("GET", OLLAMA + "/api/tags", timeout=5)).json().get("models", []):
                d = m.get("details") or {}
                inst.append({"name": m.get("name"), "size_mb": round(m.get("size", 0) / 1048576), "family": d.get("family"), "params": d.get("parameter_size"), "quant": d.get("quantization_level"), "modified": m.get("modified_at")})
            act = [m.get("name") for m in (await _http("GET", OLLAMA + "/api/ps", timeout=3)).json().get("models", [])]
        except Exception as e: err = type(e).__name__
        return {"installed": inst, "active": act, "error": err, "aliases": {"aurora-fast": "granite3.3:2b", "aurora-pro": "qwen3:4b-instruct-2507-q4_K_M"}}


    @r.get("/models")
    async def models(request: Request):
        guard(request); return await cached("models", 15, _models, fallback={"installed": [], "active": [], "error": None, "aliases": {}})

    async def _engines():
        out = {"gateway": None, "core": None, "error": None}
        try:
            g = await _gw("GET", "/v1/capabilities", timeout=20); out["gateway"] = g.json() if g.status_code == 200 else {"status": g.status_code}
        except Exception as e: out["error"] = "gateway: " + type(e).__name__
        try:
            c = await _http("GET", "http://127.0.0.1:%s/v1/engines" % os.environ.get("AUA_PROXY_CORE_PORT", "8000"), {"Authorization": "Bearer " + api_key}, timeout=10); out["core"] = c.json() if c.status_code == 200 else None
        except Exception: pass
        return out


    @r.get("/engines")
    async def engines(request: Request):
        guard(request); return await cached("engines", 30, _engines, fallback={"gateway": None, "core": None, "error": None})

    async def _guardian():
        
        try:
            g = (await _http("GET", "http://127.0.0.1:%s/v1/guardian/status" % os.environ.get("AUA_PROXY_CORE_PORT", "8000"), {"Authorization": "Bearer " + api_key}, timeout=5)).json()
        except Exception: g = None
        hb = _heartbeat()
        return {"guardian": g, "gateway_lane": hb.get("lane"), "gateway_running": hb.get("requests_running", []), "gateway_tasks": hb.get("tasks", [])}


    @r.get("/guardian")
    async def guardian(request: Request):
        guard(request); return await cached("guardian", 5, _guardian, fallback={"guardian": None})

    async def _tunnel():
        procs = _cloudflared(); res = {"running": bool(procs), "processes": [], "external_url": None, "warnings": []}
        for p in procs:
            host = None; ready = None; cands = [p["metrics"]] if p["metrics"] else ["127.0.0.1:%d" % x for x in range(20241, 20246)]
            for m in cands:
                try:
                    q = await _http("GET", "http://%s/quicktunnel" % m, timeout=1.5)
                    if q.status_code == 200 and q.json().get("hostname"): host = q.json()["hostname"]
                    rd = await _http("GET", "http://%s/ready" % m, timeout=1.5)
                    if rd.status_code in (200, 503): ready = rd.json()
                    if host or ready: break
                except Exception: continue
            tgt = p["target"] or ""
            if host: res["external_url"] = "https://" + host
            if re.search(r":8000\b|localhost:8000", tgt): res["warnings"].append("O túnel aponta para o núcleo/dashboard (porta 8000): exposição indevida. Parar já e apontar apenas ao gateway (8001).")
            elif tgt and not re.search(r":8001\b", tgt): res["warnings"].append("O destino do túnel (%s) não é o gateway 127.0.0.1:8001." % tgt)
            res["processes"].append({**p, "hostname": host, "ready": ready})
        if procs and not res["external_url"]: res["warnings"].append("Túnel ativo mas endereço não detetável (iniciar o cloudflared com --metrics 127.0.0.1:20241 para o mostrar aqui).")
        return res

    @r.get("/tunnel")
    async def tunnel(request: Request):
        guard(request); return await cached("tunnel", 3, _tunnel, fallback={"running": False, "processes": [], "external_url": None, "warnings": []})

    # ---------------------------------------------------------------- versions (STABLE / DEVELOPMENT)
    VER = {"running": None, "last": None}

    def _chan():
        if aua_defs.CHANNEL != "stable": raise HTTPException(403, "gestão de versões apenas na instância STABLE")
        import channels
        return channels

    def _chan_err(fn, *a, **k):
        ch = _chan()
        try: return fn(ch, *a, **k)
        except ch.ChannelError as e: raise HTTPException(409, str(e))

    @r.get("/versions")
    async def versions(request: Request):
        guard(request); ch = _chan()
        st = await asyncio.to_thread(ch.status); st["regression_running"] = VER["running"]; st["regression_last_error"] = VER["last"]
        st["history"] = ch.history(60)
        return st

    @r.post("/versions/checkpoint")
    async def ver_checkpoint(request: Request):
        guard(request, mutate=True); b = await request.json() if (await request.body()) else {}
        label = str(b.get("label") or "checkpoint manual")[:80]
        res = await asyncio.to_thread(_chan_err, lambda ch: ch.checkpoint(label, by="dashboard")); _audit("version_checkpoint", tag=res["tag"]); return res

    @r.post("/versions/regression")
    async def ver_regression(request: Request):
        guard(request, mutate=True); ch = _chan()
        if VER["running"]: raise HTTPException(409, "regressão já em curso")
        VER["running"] = int(time.time()); VER["last"] = None
        def work():
            try: ch.run_regression(by="dashboard")
            except Exception as e: VER["last"] = str(e)[:200]
            finally: VER["running"] = None
        asyncio.get_running_loop().run_in_executor(None, work); _audit("version_regression"); return {"started": True}

    @r.post("/versions/approve")
    async def ver_approve(request: Request):
        guard(request, mutate=True); b = await request.json(); ch = _chan()
        h = await asyncio.to_thread(lambda: ch.head(ch.DEV))
        if (b or {}).get("confirm") != h[:12]: raise HTTPException(400, "confirmation required: send {\"confirm\": \"<12 primeiros caracteres do commit>\"}")
        res = await asyncio.to_thread(_chan_err, lambda c2: c2.approve(h, by="dashboard", note=str((b or {}).get("note") or ""))); _audit("version_approve", commit=h[:12]); return res

    @r.get("/benchmarks")
    async def benchmarks(request: Request):
        guard(request); out = []
        for f in sorted((AU / "bench" / "results").glob("*/meta.json"), reverse=True)[:20]:
            try:
                m = json.loads(f.read_text(encoding="utf-8")); out.append({"kind": "benchmark", "id": f.parent.name, "mtime": int(f.stat().st_mtime), "cases": m.get("cases"), "summary": m.get("summary"), "suite": Path(str(m.get("suite", ""))).name})
            except (OSError, ValueError): pass
        t = AU / "reports" / "test_report.json"
        try:
            j = json.loads(t.read_text(encoding="utf-8")); res = j.get("results", [])
            out.insert(0, {"kind": "test", "id": "test_report", "mtime": int(t.stat().st_mtime), "state": j.get("state"), "started": j.get("started"), "all_passed": j.get("all_passed"),
                           "passed": sum(1 for x in res if x.get("ok")), "total": len(res), "failed": [x.get("test") for x in res if not x.get("ok")][:20]})
        except (OSError, ValueError): pass
        return {"items": out}

    # ------------------------------------------------------------ keys
    def _row(e, hb, ks):
        s = ks.key_stats(e["id"]); run = [x for x in hb.get("tasks", []) if x.get("key") == e["id"]] + [x for x in hb.get("requests_running", []) if x.get("key") == e["id"]]
        return {k: v for k, v in e.items() if k != "events"} | {"stats": s, "running": len(run), "construpilot": _is_cp(e)}

    @r.get("/keys")
    async def keys(request: Request):
        guard(request); STORE.refresh(); hb = _heartbeat()
        return {"keys": [_row(e, hb, STORE) for e in keystore.list_keys()], "gateway": {"up": hb["alive"], "enforces_limits": "limits_v1" in hb.get("features", [])}}

    async def _tunnel_url():
        try:
            for p in _cloudflared():
                for m in ([p["metrics"]] if p["metrics"] else ["127.0.0.1:%d" % x for x in range(20241, 20246)]):
                    try:
                        q = await _http("GET", "http://%s/quicktunnel" % m, timeout=1.2)
                        if q.status_code == 200 and q.json().get("hostname"): return "https://" + q.json()["hostname"]
                    except Exception: continue
        except Exception: pass
        return None

    async def _integration_for(e, key=None):
        u = await _tunnel_url()
        return _integration(e, key, (u or "http://127.0.0.1:8001") + "/v1", bool(u))

    def _fields(b):
        f = {k: b[k] for k in ("label", "client", "description", "scopes", "models", "engines", "rate_chat", "rate_steps", "max_steps", "max_conc", "daily_requests",
                               "daily_tokens", "monthly_tokens", "delegate_tenants") if k in b}
        if "name" in b: f["label"] = b["name"]
        if "expires_at" in b: f["expires_at"] = _expiry(b["expires_at"])
        return f

    def _wrap(fn, *a, **k):
        try: return fn(*a, **k)
        except keystore.KeyError_ as e: raise HTTPException(400 if "not found" not in str(e) else 404, str(e))

    @r.post("/keys")
    async def create_key(request: Request):
        guard(request, mutate=True); b = await request.json(); f = _fields(b)
        if not f.get("label"): raise HTTPException(400, "name required")
        label = f.pop("label")
        if b.get("access") == "all": f["scopes"] = list(aua_defs.SCOPES)          # «Todas as capacidades disponíveis»: every public capability, never anything administrative
        elif b.get("access") == "restricted" and not f.get("scopes"): raise HTTPException(400, "escolha pelo menos uma permissão")
        f.setdefault("scopes", list(aua_defs.DEFAULT_SCOPES))
        tok, kid = _wrap(keystore.create, label, created_by="admin", **f); _audit("key_create", key=kid)
        e = keystore.get(kid)
        return {"key": tok, "id": kid, "entry": e, "integration": await _integration_for(e, tok), "notice": "Guarde esta chave agora: não voltará a ser mostrada."}

    @r.get("/keys/{kid}")
    async def key_detail(kid: str, request: Request):
        guard(request); STORE.refresh(); hb = _heartbeat(); e = _wrap(keystore.get, kid)
        return {**_row(e, hb, STORE), "events": (e.get("events") or [])[-60:][::-1], "running_detail": [x for x in hb.get("tasks", []) if x.get("key") == kid]}

    @r.patch("/keys/{kid}")
    async def key_update(kid: str, request: Request):
        guard(request, mutate=True); f = _fields(await request.json()); e = _wrap(keystore.update, kid, actor="admin", **f); _audit("key_update", key=kid, fields=sorted(f)); return e

    async def _cancel(kid):
        hb = _heartbeat()
        if not hb["alive"] or "control_v1" not in hb.get("features", []): return {"cancelled": None, "note": "gateway antigo ou parado: o cancelamento remoto exige a versão atualizada do gateway"}
        d = DATA / "control"; d.mkdir(parents=True, exist_ok=True); name = "cancel-%s-%s" % (kid, secrets.token_hex(4))
        tmp = d / (name + ".tmp"); tmp.write_text(json.dumps({"op": "cancel_key", "key": kid, "ts": int(time.time())}), encoding="utf-8"); os.replace(tmp, d / (name + ".json"))
        for _ in range(40):
            await asyncio.sleep(0.15)
            if (d / (name + ".done")).exists():
                try: n = json.loads((d / (name + ".done")).read_text(encoding="utf-8")).get("cancelled")
                except (OSError, ValueError): n = None
                return {"cancelled": n}
        return {"cancelled": None, "note": "sem confirmação do gateway"}

    def _confirm(b, kid):
        if (b or {}).get("confirm") != kid: raise HTTPException(400, "confirmation required: send {\"confirm\": \"<key id>\"}")

    @r.post("/keys/{kid}/suspend")
    async def key_suspend(kid: str, request: Request):
        guard(request, mutate=True); b = await request.json() if (await request.body()) else {}
        e = _wrap(keystore.suspend, kid, actor="admin"); _audit("key_suspend", key=kid)
        return {"entry": e, "cancel": await _cancel(kid) if b.get("cancel_tasks") else None}

    @r.post("/keys/{kid}/reactivate")
    async def key_reactivate(kid: str, request: Request):
        guard(request, mutate=True); e = _wrap(keystore.reactivate, kid, actor="admin"); _audit("key_reactivate", key=kid); return {"entry": e}

    @r.post("/keys/{kid}/revoke")
    async def key_revoke(kid: str, request: Request):
        guard(request, mutate=True); b = await request.json(); _confirm(b, kid)
        _wrap(keystore.get, kid)
        if keystore.get(kid)["state"] == "revoked": raise HTTPException(400, "already revoked")
        keystore.revoke(kid, actor="admin"); _audit("key_revoke", key=kid)
        return {"entry": keystore.get(kid), "cancel": await _cancel(kid) if b.get("cancel_tasks", True) else None}

    @r.post("/keys/{kid}/rotate")
    async def key_rotate(kid: str, request: Request):
        guard(request, mutate=True); b = await request.json(); _confirm(b, kid)
        tok, nid = _wrap(keystore.rotate_key, kid, int(b.get("grace_seconds") or 0), "admin"); _audit("key_rotate", key=kid, new=nid)
        e = keystore.get(nid)
        return {"key": tok, "id": nid, "entry": e, "old": keystore.get(kid), "integration": await _integration_for(e, tok), "notice": "Guarde a nova chave agora: não voltará a ser mostrada."}

    @r.post("/keys/{kid}/cancel-tasks")
    async def key_cancel(kid: str, request: Request):
        guard(request, mutate=True); _confirm(await request.json(), kid); _wrap(keystore.get, kid); _audit("key_cancel_tasks", key=kid); return await _cancel(kid)

    @r.get("/keys/{kid}/integration")
    async def key_integration(kid: str, request: Request):
        guard(request); return {"text": await _integration_for(_wrap(keystore.get, kid))}

    # ------------------------------------------------------------ requests / usage
    def _ev(e, km):
        k = km.get(e.get("k", ""), {})
        return {"t": e["t"], "key": e.get("k", ""), "client": k.get("client") or k.get("label") or ("(sem chave válida)" if not e.get("k") else "(removida)"), "method": e.get("m"), "path": e.get("p"),
                "status": e.get("s"), "ms": e.get("ms"), "model": e.get("mo"), "engines": e.get("en"), "tokens_in": e.get("ti", 0), "tokens_out": e.get("to", 0), "rejected": e.get("rj"), "internal": bool(k.get("internal"))}

    @r.get("/requests")
    async def requests_feed(request: Request, limit: int = 100, key: str = None, status: str = None, since: float = 0):
        guard(request); STORE.refresh(); km = _keymap()
        return {"now": time.time(), "items": [_ev(e, km) for e in STORE.feed(min(max(limit, 1), 500), key, status, since)]}

    @r.get("/usage")
    async def usage_view(request: Request, days: int = 14):
        guard(request); STORE.refresh(); km = _keymap(); days = min(max(days, 1), 90); by = {}
        for kid, k in km.items():
            s = STORE.key_stats(kid); c = by.setdefault(k.get("client") or k["label"], {"client": k.get("client") or k["label"], "keys": 0, "requests": 0, "tokens_in": 0, "tokens_out": 0, "errors": 0, "rejected": 0, "today_tokens": 0, "last_used": None, "internal": bool(k.get("internal"))})
            c["keys"] += 1; c["requests"] += s["requests"]; c["tokens_in"] += s["tokens_in"]; c["tokens_out"] += s["tokens_out"]; c["errors"] += s["errors"]; c["rejected"] += s["rejected"]
            c["today_tokens"] += s["consumed"]["day_tokens"]; c["last_used"] = max(filter(None, [c["last_used"], s["last_used"]]), default=None)
        cp = [k for k in km.values() if _is_cp(k)]; cps = [STORE.key_stats(k["id"]) for k in cp]
        agg = lambda f: sum(s[f] for s in cps)
        card = {"found": bool(cp), "keys": [{"id": k["id"], "state": k["state"], "prefix": "cpk_" if not k.get("created_by") or k.get("legacy") else None} for k in cp],
                "requests": agg("requests"), "tokens_in": agg("tokens_in"), "tokens_out": agg("tokens_out"), "errors": agg("errors"), "rejected": agg("rejected"),
                "today_requests": sum(s["consumed"]["day_requests"] for s in cps), "today_tokens": sum(s["consumed"]["day_tokens"] for s in cps),
                "month_tokens": sum(s["consumed"]["month_tokens"] for s in cps), "last_used": max([s["last_used"] for s in cps if s["last_used"]], default=None),
                "mean_ms": next((s["mean_ms"] for s in cps if s["mean_ms"]), None), "p95_ms": max([s["p95_ms"] or 0 for s in cps], default=0) or None}
        return {"history": STORE.history(days), "by_client": sorted(by.values(), key=lambda x: -x["requests"]), "construpilot": card, "retention_days": usage.RETENTION_DAYS, "day_is": "UTC"}

    # ------------------------------------------------------------ lab (tests through the real gateway)
    @r.post("/lab/proxy")
    async def lab(request: Request):
        guard(request, mutate=True)
        if int(request.headers.get("content-length") or 0) > 16 * 1024 * 1024: raise HTTPException(413, "too large")
        b = await request.json(); m, p = str(b.get("method", "POST")).upper(), str(b.get("path", ""))
        if (m, p) not in LAB_ALLOW: raise HTTPException(400, "endpoint not allowed in the lab")
        t0 = time.monotonic()
        try: resp = await _gw(m, p, b.get("body") if m == "POST" else None, 130)
        except Exception as e: return {"status": 0, "error": "gateway indisponível (%s)" % type(e).__name__, "ms": int((time.monotonic() - t0) * 1000)}
        try: body = resp.json()
        except ValueError: body = resp.text[:4000]
        return {"status": resp.status_code, "ms": int((time.monotonic() - t0) * 1000), "request_id": resp.headers.get("x-request-id"), "body": body}

    return r
