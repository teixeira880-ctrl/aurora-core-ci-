"""Aurora Unified API gateway: the only remote entry. Auth -> per-key limits -> core (Guardian, shared fair queue) / worker engines."""
import asyncio, base64, contextlib, decimal, hashlib, json, logging, logging.handlers, os, re, secrets, struct, time, uuid
from collections import defaultdict, deque
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
import usage as usagemod, aua_defs
import config, keystore, core_client, lane, registry, tasks, translate, files as filestore, orchestrator, worker_client, extras, visao_chat, authlimit, authz, calc_inputs, plausibility, aprender_api
import conversations, accounts, websearch
from errors import ApiError, render, overloaded

config.LOGS.mkdir(parents=True, exist_ok=True)
log = logging.getLogger("aua"); log.setLevel(logging.INFO)
_h = logging.handlers.RotatingFileHandler(config.LOGS / "gateway.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
_h.setFormatter(logging.Formatter("%(asctime)s %(message)s")); log.addHandler(_h)

# (method, path) -> scope ; None = any authenticated key
ROUTES = {("GET", "/health"): None, ("GET", "/ready"): None, ("GET", "/v1/models"): None, ("GET", "/v1/capabilities"): None,
          ("POST", "/v1/chat/completions"): "chat", ("POST", "/v1/responses"): "chat", ("POST", "/v1/messages"): "chat",
          ("POST", "/v1/embeddings"): "embeddings", ("POST", "/v1/calculations"): "calc", ("POST", "/v1/tasks"): "chat",
          ("POST", "/v1/files"): "files", ("GET", "/v1/files"): "files",
          ("POST", "/v1/documents/analyze"): "documents", ("POST", "/v1/images/analyze"): "vision",
          ("POST", "/v1/images/generations"): "chat", ("POST", "/v1/images/edits"): "vision",
          ("POST", "/v1/aurora/run"): "orchestrate", ("POST", "/v1/plans/read"): "plans", ("POST", "/v1/audio/speech"): "chat", ("POST", "/v1/videos"): "orchestrate", ("POST", "/v1/aurora/code"): "orchestrate", ("POST", "/v1/aurora/mcp/test"): "orchestrate", ("POST", "/v1/aurora/screen"): "vision", ("POST", "/v1/aurora/memory"): "memory"}
DYN = [(re.compile(r"^/v1/tasks/task_[0-9a-f]{20}$"), ("GET", "DELETE"), "chat"),
       (re.compile(r"^/v1/files/file-[0-9a-f]{24}(/content)?$"), ("GET", "DELETE"), "files"),
       (re.compile(r"^/v1/aurora/videos/[0-9a-f]{32}$"), ("GET",), "orchestrate"),
       (re.compile(r"^/v1/videos/video_[0-9a-f]{32}(/content)?$"), ("GET",), "orchestrate")]
_VIDEO_MP4 = re.compile(r"^/v1/aurora/(videos|modelos3d)/[0-9a-f]{32}/content$")   # o id aleatório (24 h) é o acesso: o <video> não envia a chave
UPLOAD = {"/v1/files", "/v1/documents/analyze", "/v1/images/analyze", "/v1/aurora/run", "/v1/tasks", "/v1/images/edits", "/v1/videos", "/v1/plans/read"}


def is_multipart(ctype): return (ctype or "").lower().startswith("multipart/form-data")


def upload_limit(path, ctype):
    """Body cap per request. The BIM-sized cap applies only to multipart uploads to /v1/files (the handler uses the same
    is_multipart predicate); JSON/base64 bodies on every upload path keep the pre-BIM 12 MB cap."""
    if path == "/v1/files" and is_multipart(ctype): return config.MAX_UPLOAD
    return config.MAX_UPLOAD_OTHER if path in UPLOAD else config.MAX_BODY
LIGHT = {"/health", "/ready", "/v1/models", "/v1/capabilities"}
_hits, _turns, _inflight = defaultdict(deque), {}, defaultdict(int)
fails = authlimit.FailureLimiter()     # F01: per-client / per-key failure limits; never applied to a valid key
# Login has its own limiter (accounts.py): per client and per username, no shared global breaker with API-key failures
login_fails = authlimit.FailureLimiter(per_client=int(os.environ.get("AUA_LOGIN_FAIL_PER_CLIENT", "20")),
                                       per_key=int(os.environ.get("AUA_LOGIN_FAIL_PER_USER", "10")), global_limit=10 ** 9)
LOGIN_CONCURRENCY = 4
_login_slots = asyncio.Semaphore(LOGIN_CONCURRENCY)
video_limits = websearch.Limits(per_client=int(os.environ.get("AUA_VIDEO_PER_CLIENT", "120")), global_min=int(os.environ.get("AUA_VIDEO_GLOBAL", "1200")), global_day=10 ** 9)
ledger = usagemod.Store(); ledger.refresh(); ledger.purge_old()      # counters survive restarts (rebuilt from the usage files)
_running = {}                                                          # rid -> {key, path, t0, task}: live requests (metadata only)
STARTED = int(time.time()); CONTROL = config.DATA / "control"; HEARTBEAT = config.DATA / "gateway.json"
FEATURES = ["admin_v1", "limits_v1", "usage_v1", "control_v1"]
CAPTURE = {"/v1/chat/completions", "/v1/responses", "/v1/messages", "/v1/embeddings", "/v1/aurora/run", "/v1/documents/analyze", "/v1/images/analyze", "/v1/calculations"}
ROUTE_ENGINE = {"/v1/chat/completions": "chat", "/v1/responses": "chat", "/v1/messages": "chat", "/v1/embeddings": "embeddings",
                "/v1/calculations": "concrete", "/v1/aurora/memory": "memory"}
MODEL_PATHS = {"/v1/chat/completions", "/v1/responses", "/v1/messages", "/v1/embeddings"}
_RX_USAGE = re.compile(rb'"usage"\s*:\s*(\{[^{}]*\})'); _RX_MODEL = re.compile(rb'"model"\s*:\s*"([^"]{1,60})"'); _RX_PLAN = re.compile(rb'"plan"\s*:\s*(\[[^\]]{0,300}\])')


def _extract(raw):
    """Token counts / model / engines from a JSON response body, without logging or keeping any content."""
    tin = tout = 0; model = ""; engines = []
    m = _RX_USAGE.search(raw)
    if m:
        try:
            u = json.loads(m.group(1)); tin = int(u.get("prompt_tokens", u.get("input_tokens", 0)) or 0); tout = int(u.get("completion_tokens", u.get("output_tokens", 0)) or 0)
        except (ValueError, TypeError): pass
    m = _RX_MODEL.search(raw); model = m.group(1).decode("utf-8", "replace") if m else ""
    m = _RX_PLAN.search(raw)
    if m:
        try: engines = list(dict.fromkeys(str(x).split(":")[0] for x in json.loads(m.group(1))))
        except (ValueError, TypeError): pass
    return tin, tout, model, engines


def _midnight_retry(): return str(max(1, 86400 - int(time.time()) % 86400))


def _style(path): return "anthropic" if path == "/v1/messages" else "openai"


async def _send(send, e, path, rid):
    r = render(e, _style(path)); r.headers["X-Request-Id"] = rid
    await r({"type": "http"}, None, send)


LOGIN = ("POST", "/v1/auth/login")
async def _login(scope, receive, send, hdr, rid):
    """Account login (accounts.py). Handled before key checks because the caller has no credential yet: bounded body,
    F01 failure limits per client AND per username, scrypt off the event loop, no secret ever logged."""
    t0, path, client = time.monotonic(), LOGIN[1], login_fails.client_id(scope, hdr)
    async def fail(e, ident=None, log=True):
        if ident: login_fails.record(client, ident)
        if log: ledger.record(key="", method="POST", path=path, status=e.status, ms=int((time.monotonic() - t0) * 1000), rej=e.code, rid=rid)
        await _send(send, e, path, rid)
    if login_fails.blocked(client):           # cheap refusal, no ledger write (as F01)
        return await fail(ApiError(429, "rate_limit_exceeded", "Too many failed attempts from this client", {"Retry-After": "60"}), log=False)
    body, end = b"", time.monotonic() + 10
    while True:
        try: msg = await asyncio.wait_for(receive(), max(0.1, end - time.monotonic()))
        except asyncio.TimeoutError: return await fail(ApiError(408, "request_timeout", "Body timeout"))
        if msg["type"] == "http.disconnect": return
        body += msg.get("body", b"")
        if len(body) > 4096: return await fail(ApiError(413, "request_too_large", "Request body too large"))
        if not msg.get("more_body"): break
    try: b = json.loads(body); user, pw = b["username"], b["password"]
    except (ValueError, KeyError, TypeError): user = pw = None
    if not isinstance(user, str) or not isinstance(pw, str) or len(user) > 64 or len(pw) > accounts.MAX_PW:
        return await fail(ApiError(400, "invalid_request_error", "username and password (strings, at most 64 and %d characters) are required" % accounts.MAX_PW))
    ident = "u:" + hashlib.sha256(user.strip().lower().encode()).hexdigest()[:16]
    if login_fails.blocked(client, ident):
        return await fail(ApiError(429, "rate_limit_exceeded", "Too many failed attempts for this account", {"Retry-After": "60"}), log=False)
    if _login_slots.locked():                 # bounded scrypt work: a burst of logins cannot queue without limit
        return await fail(ApiError(503, "overloaded", "Too many logins in progress; try again", {"Retry-After": "2"}), log=False)
    async with _login_slots: res = await asyncio.to_thread(accounts.login, user, pw)
    if res is None: return await fail(ApiError(401, "invalid_credentials", "Invalid username or password"), ident)
    if res.get("unavailable"): return await fail(ApiError(403, "account_unavailable", "This account is not available; contact the administrator"))
    ledger.record(key="usr:" + res["user_id"], method="POST", path=path, status=200, ms=int((time.monotonic() - t0) * 1000), rid=rid, light=True)
    r = JSONResponse({"object": "session", **res}, headers={"Cache-Control": "no-store", "X-Request-Id": rid})
    await r({"type": "http"}, None, send)


_TENANT_RE = re.compile(r"^[A-Za-z0-9._:@-]{1,64}$")
def _owner(key, tenant):
    """Isolation identity derived from the SERVER-issued key id (immutable, random). A client-supplied tenant only
    sub-partitions inside that key, and only if the key was created with delegate_tenants. Labels play no part."""
    return hashlib.sha256(("k:" + key["id"] + ("|t:" + tenant if tenant else "")).encode()).hexdigest()[:12]


def _limited(q, limit, now):
    while q and now - q[0] > 60: q.popleft()
    if len(q) >= limit: return True
    q.append(now); return False


class Guard:
    def __init__(self, app): self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http": return await self.app(scope, receive, send)
        method, path = scope["method"], scope["path"]
        rid = uuid.uuid4().hex[:16]
        if _MAINT["on"] and path not in ("/health", "/ready"):          # maintenance mode (set by the supervisor): clients get 503, nothing reaches the engines
            return await _send(send, ApiError(503, "maintenance", _MAINT.get("message") or "Aurora em manutenção; tente novamente em breve.", {"Retry-After": "30"}), path, rid)
        if method == "GET" and _VIDEO_MP4.match(path):   # sem chave (o <video> não a envia): F1-V1, limite por cliente e global
            try: video_limits.take(login_fails.client_id(scope, {k.decode().lower(): v.decode("latin-1") for k, v in scope["headers"]}))
            except websearch.Limited: return await _send(send, ApiError(429, "rate_limited", "Too many video requests", {"Retry-After": "30"}), path, rid)
            return await self.app(scope, receive, send)
        hdr = {k.decode().lower(): v.decode("latin-1") for k, v in scope["headers"]}
        if (method, path) == LOGIN: return await _login(scope, receive, send, hdr, rid)
        a = hdr.get("authorization", ""); tok = a[7:].strip() if a[:7].lower() == "bearer " else hdr.get("x-api-key", "").strip()
        now = time.time(); user = None
        if tok.startswith(accounts.SESSION_PREFIX): key, why, user = await asyncio.to_thread(accounts.lookup_session, tok)   # account session -> its policy record
        else: key, why = keystore.lookup(tok)    # F01: the key is checked FIRST; failure limits only ever apply to requests without a valid key
        if why is not None:
            client = fails.client_id(scope, hdr); bad_id = key["id"] if key else None
            if fails.blocked(client, bad_id):    # cheap refusal: no ledger write, so floods cannot turn into disk writes
                return await _send(send, ApiError(429, "rate_limit_exceeded", "Too many failed attempts from this client", {"Retry-After": "60"}), path, rid)
            fails.record(client, bad_id)
        t_in = time.monotonic(); who = ""; light = path in LIGHT or method in ("GET", "DELETE") or conversations.is_light(method, path)
        route = (method, path); scope_needed, known = ROUTES.get(route), route in ROUTES
        if not known:
            for rx, methods, sc in DYN:
                if rx.match(path) and method in methods: known, scope_needed = True, sc
        npath = path if route in ROUTES else (re.sub(r"(?:file-|task_|conv_)[0-9a-f]{20,}", "{id}", path) if known else "?")
        async def _rj(e):                          # reject + account (metadata only)
            ledger.record(key=who, method=method, path=npath, status=e.status, ms=int((time.monotonic() - t_in) * 1000), rej=e.code, rid=rid, light=light)
            await _send(send, e, path, rid)
        if why == "invalid":
            return await _rj(ApiError(401, "invalid_api_key", "Invalid API key", {"WWW-Authenticate": "Bearer"}))
        who = key["id"]
        if why == "suspended": return await _rj(ApiError(403, "key_suspended", "API key suspended"))
        if why in ("revoked", "expired"): return await _rj(ApiError(401, "invalid_api_key", "API key " + why, {"WWW-Authenticate": "Bearer"}))
        if not known: return await _rj(ApiError(404, "not_found", "Not found"))
        if scope_needed and scope_needed not in key["scopes"]:
            return await _rj(ApiError(403, "permission_denied", "Key lacks required permission"))
        kid = key["id"]
        if not light:                              # per-key daily request / daily+monthly token limits (running requests count too)
            cons = ledger.consumed(kid, now)
            if key.get("daily_requests") and cons["day_requests"] + _inflight[kid] >= key["daily_requests"]:
                return await _rj(ApiError(429, "daily_request_limit_exceeded", "Daily request limit reached for this key", {"Retry-After": _midnight_retry()}))
            if key.get("daily_tokens") and cons["day_tokens"] >= key["daily_tokens"]:
                return await _rj(ApiError(429, "daily_token_limit_exceeded", "Daily token limit reached for this key", {"Retry-After": _midnight_retry()}))
            if key.get("monthly_tokens") and cons["month_tokens"] >= key["monthly_tokens"]:
                return await _rj(ApiError(429, "monthly_token_limit_exceeded", "Monthly token limit reached for this key", {"Retry-After": "3600"}))
        # ---- rate limits: independent requests vs internal steps of a server-issued turn
        turn_id, new_turn = hdr.get("x-aurora-turn", ""), None
        for t in [t for t, v in _turns.items() if v["exp"] < now]: _turns.pop(t, None)
        if light:
            if _limited(_hits[(kid, "light")], config.RATE_LIGHT, now):
                return await _rj(ApiError(429, "rate_limit_exceeded", "Rate limit exceeded", {"Retry-After": "10"}))
        else:
            tv = _turns.get(turn_id)
            if tv and tv["key"] == kid and tv["steps"] < key.get("max_steps", config.DEFAULT_MAX_STEPS):
                tv["steps"] += 1
                if _limited(_hits[(kid, "steps")], key.get("rate_steps", config.DEFAULT_RATE_STEPS), now):
                    return await _rj(ApiError(429, "rate_limit_exceeded", "Step rate limit exceeded", {"Retry-After": "5"}))
            else:
                if tv and tv["key"] == kid:
                    return await _rj(ApiError(429, "rate_limit_exceeded", "Step limit for this turn reached; start a new turn", {"Retry-After": "5"}))
                if _limited(_hits[(kid, "heavy")], key.get("rate_chat", config.DEFAULT_RATE_CHAT), now):
                    return await _rj(ApiError(429, "rate_limit_exceeded", "Rate limit exceeded", {"Retry-After": "30"}))
                new_turn = "turn_" + secrets.token_hex(10); _turns[new_turn] = {"key": kid, "exp": now + config.TURN_TTL, "steps": 0}
            if _inflight[kid] >= key.get("max_conc", config.DEFAULT_MAX_CONC):     # early, cheap pre-check (no body read yet); authoritative check below
                return await _rj(ApiError(429, "rate_limit_exceeded", "Too many concurrent requests for this key", {"Retry-After": "2"}))
        body = b""
        if method == "POST":
            limit = upload_limit(path, hdr.get("content-type", ""))
            try: cl = int(hdr.get("content-length", "0"))
            except ValueError: cl = 0
            if cl > limit: return await _rj(ApiError(413, "request_too_large", "Request body too large"))
            end = time.monotonic() + (30 if path in UPLOAD else 90 if cl > 4_000_000 else 10)   # pedidos grandes (PDF até 40 MB) têm mais tempo
            while True:
                try: msg = await asyncio.wait_for(receive(), max(0.1, end - time.monotonic()))
                except asyncio.TimeoutError: return await _rj(ApiError(408, "request_timeout", "Body timeout"))
                if msg["type"] == "http.disconnect": return
                body += msg.get("body", b"")
                if len(body) > limit: return await _rj(ApiError(413, "request_too_large", "Request body too large"))
                if not msg.get("more_body"): break
        if method == "POST" and (key.get("models") or key.get("engines")):
            try: pb = json.loads(body) if body else {}
            except ValueError: pb = {}
            pb = pb if isinstance(pb, dict) else {}
            inner = pb.get("input") if path == "/v1/tasks" and isinstance(pb.get("input"), dict) else pb
            ptype = pb.get("type") if path == "/v1/tasks" else None
            if key.get("models") and (path in MODEL_PATHS or ptype == "chat"):
                mdl = inner.get("model") or ("aurora-embed-m3" if path == "/v1/embeddings" else None)
                if not mdl: return await _rj(ApiError(400, "invalid_request_error", "This key is limited to specific models: 'model' is required"))
                if mdl not in key["models"]: return await _rj(ApiError(403, "model_not_allowed", "Model not authorised for this key"))
            eng = ROUTE_ENGINE.get(path) or ({"chat": "chat", "calculation": "concrete"}.get(ptype) if ptype else None)
            if key.get("engines") and eng and eng not in key["engines"]:
                return await _rj(ApiError(403, "engine_not_allowed", "Engine not authorised for this key"))
        tenant = hdr.get("x-aurora-tenant") or ""
        if tenant and not key.get("delegate_tenants"):
            return await _rj(ApiError(400, "invalid_request_error", "X-Aurora-Tenant requires a key with delegated tenants"))
        if tenant and not _TENANT_RE.match(tenant):
            return await _rj(ApiError(400, "invalid_request_error", "Invalid X-Aurora-Tenant"))
        scope["aua"] = {"key": key, "rid": rid, "tenant": tenant, "owner": _owner(key, tenant), "ctype": hdr.get("content-type", ""),
                        "user": user, "session": tok if user else None,
                        "turn": turn_id if turn_id in _turns else new_turn}
        sent = False; gone = asyncio.Event()
        async def watch():                       # sole consumer of the real receive(): detects the client leaving
            while True:
                m = await receive()
                if m["type"] == "http.disconnect": gone.set(); return
        async def rcv():
            nonlocal sent
            if not sent: sent = True; return {"type": "http.request", "body": body, "more_body": False}
            await gone.wait(); return {"type": "http.disconnect"}
        status = [0]; cap = [bytearray(), False]; errcap = bytearray()
        async def snd(m):
            if m["type"] == "http.response.body" and cap[1] and len(cap[0]) < 2_500_000: cap[0] += m.get("body", b"")
            if m["type"] == "http.response.body" and status[0] >= 400 and len(errcap) < 4096: errcap.extend(m.get("body", b"")[:4096 - len(errcap)])
            if m["type"] == "http.response.start":
                status[0] = m["status"]; m = dict(m); cap[1] = m["status"] == 200 and (path in CAPTURE or conversations.CAPTURE_RX.match(path)) and "sse_accounting" not in scope["aua"]
                extra = [(b"x-request-id", rid.encode()), (b"x-aurora-gateway", registry.VERSION.encode())]
                if scope["aua"]["turn"]: extra.append((b"x-aurora-turn", scope["aua"]["turn"].encode()))
                m["headers"] = list(m["headers"]) + extra
            await send(m)
        t0 = time.monotonic()
        # Per-key concurrency cap: the AUTHORITATIVE check and the reservation are adjacent with NO await in between (single
        # event loop), after the body has been read. The pre-check above is not enough: the body read awaits, so two requests
        # could both pass it before either incremented _inflight (time-of-check/time-of-use; Gate B CI run 47373642687).
        if not light:
            if _inflight[kid] >= key.get("max_conc", config.DEFAULT_MAX_CONC):
                return await _rj(ApiError(429, "rate_limit_exceeded", "Too many concurrent requests for this key", {"Retry-After": "2"}))
            # daily request quota: same TOCTOU as the concurrency cap (documented open in FALHAS_INTERMITENTES_P4.md); the early check
            # above stays as a cheap filter, this one is authoritative because it is adjacent to the reservation (no await in between)
            if key.get("daily_requests") and ledger.consumed(kid, now)["day_requests"] + _inflight[kid] >= key["daily_requests"]:
                return await _rj(ApiError(429, "daily_request_limit_exceeded", "Daily request limit reached for this key", {"Retry-After": _midnight_retry()}))
            _inflight[kid] += 1
        app_task, wt = asyncio.ensure_future(self.app(scope, rcv, snd)), asyncio.ensure_future(watch())
        _running[rid] = {"key": kid, "path": npath, "t0": t0, "task": app_task, "light": light}
        try:
            await asyncio.wait({app_task, wt}, return_when=asyncio.FIRST_COMPLETED)
            if not app_task.done():              # client left: cancel the work (closes the core / worker connections -> engine resources freed)
                app_task.cancel(); status[0] = status[0] or 499
                try: await app_task
                except (asyncio.CancelledError, Exception): pass
            elif app_task.cancelled():           # cancelled from outside (administrator): answer instead of dropping the connection
                if status[0] == 0:
                    status[0] = 409; await _send(send, ApiError(409, "request_cancelled", "Request cancelled by an administrator"), path, rid)
            else: app_task.result()
        finally:
            wt.cancel(); _running.pop(rid, None)
            if not light: _inflight[kid] -= 1
            # phase II (independent review, GEN-3 residual): recorded also when the handler ends in an unhandled exception,
            # so such requests count against the daily quota and are logged (500). No await between the release and the record.
            tin, tout, mdl, engs = scope["aua"].get("sse_accounting") or (_extract(bytes(cap[0])) if cap[0] else (0, 0, "", []))
            st = status[0] or 500; rj = "permission_denied" if st in (401, 403) else ("rate_limited" if st == 429 else "")
            ledger.record(key=kid, method=method, path=npath, status=st, ms=int((time.monotonic() - t0) * 1000), model=mdl, engines=engs or ([ROUTE_ENGINE[path]] if st == 200 and path in ROUTE_ENGINE else []),
                          tin=tin, tout=tout, rej=rj, rid=rid, light=light, er=_erro_resumo(errcap) if st >= 400 else "")
            log.info("rid=%s key=%s %s %s -> %s %.2fs", rid, kid, method, npath, st, time.monotonic() - t0)


def _erro_resumo(b):
    """Tipo e modelo da mensagem de erro, sem conteúdo do utilizador (corta no primeiro ':' e em aspas)."""
    try:
        e = json.loads(bytes(b).decode("utf-8", "replace")); e = e.get("error", e) if isinstance(e, dict) else {}
        if not isinstance(e, dict): return ""
        t = str(e.get("type") or e.get("code") or "")[:40]
        msg = re.split(r"[:«\"“(]", str(e.get("message") or e.get("detail") or ""), 1)[0].strip()[:80]
        return (t + "|" + msg) if msg else t
    except Exception: return "?"


app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(Guard)


@app.exception_handler(ApiError)
async def _api_err(request: Request, e: ApiError): return render(e, _style(request.url.path))


def _ctx(request): return request.scope["aua"]
def _principal(c): return "gw:" + c["key"]["id"]


async def _json(request):
    try: b = json.loads(await request.body())
    except ValueError: raise ApiError(400, "invalid_request_error", "Invalid JSON")
    if not isinstance(b, dict): raise ApiError(400, "invalid_request_error", "Body must be a JSON object")
    return b


async def _core_chat(payload, principal, policy):
    policy.require_model(payload.get("model"))   # F03: the RESOLVED model is authorised on every path that reaches the core
    async with lane.heavy.slot():
        r = await core_client.call("POST", "/v1/chat/completions", payload, principal)
    if r.status != 200 or not isinstance(r.body, dict):
        code = 400 if 400 <= r.status < 500 else 502
        raise ApiError(code, "invalid_request_error" if code == 400 else "bad_gateway", "Request rejected by Aurora core" if code == 400 else "Aurora core error")
    return r


async def _vision_chat(c, fn, b):
    """S11: the same up-front decision as the extras photo step (scope vision, engine image, model aurora-vision), then the
    vision model through the Core and its Guardian only (extras.core_vision)."""
    pol = authz.Policy(c["key"]); pol.require_extra("image")
    visao_chat.POLICY.set(pol)   # ficheiros anexos (não imagens): passo readfile + scope do tipo (revisão fase II, D1)
    extras.PRINCIPAL.set(_principal(c))
    async with lane.heavy.slot():
        r = await fn(b, c["rid"])
    r["model"] = "aurora-vision"
    return r


def _vision_headers(c): return {"X-Aurora-Trace": c["rid"], "X-Aurora-Components": "gateway,core-guardian,vision"}


def _headers(r, rid):
    return {"X-Aurora-Core-Request-Id": r.request_id, "X-Aurora-Guardian": r.guardian,
            "X-Aurora-Components": "gateway,core-guardian,core-chat,ollama", "X-Aurora-Trace": rid}


# ---------------------------------------------------------------- accounts (accounts.py); login is handled in the Guard (LOGIN)
ROUTES.update({("GET", "/v1/auth/me"): None, ("POST", "/v1/auth/logout"): None, ("POST", "/v1/auth/password"): None})
LIGHT.update({"/v1/auth/me", "/v1/auth/logout"})


@app.get("/v1/auth/me")
async def auth_me(request: Request):
    c = _ctx(request); k = c["key"]
    pol = {"scopes": k.get("scopes", []), "models": k.get("models", []), "engines": k.get("engines", [])}
    if c.get("user"): return {"object": "identity", "type": "account", "user": c["user"], **pol}
    return {"object": "identity", "type": "api_key", "key_id": k["id"], **pol}


@app.post("/v1/auth/logout")
async def auth_logout(request: Request):
    c = _ctx(request)
    if not c.get("session"): raise ApiError(400, "invalid_request_error", "Only account sessions can log out; API keys are revoked by the administrator")
    await asyncio.to_thread(accounts.logout, c["session"]); return {"object": "session", "logged_out": True}


@app.post("/v1/auth/password")
async def auth_password(request: Request):
    c = _ctx(request)
    if not c.get("session"): raise ApiError(400, "invalid_request_error", "Password changes need an account session")
    b = await _json(request); old, new = b.get("current_password"), b.get("new_password")
    if not isinstance(old, str) or not isinstance(new, str): raise ApiError(400, "invalid_request_error", "current_password and new_password are required")
    client, ident = login_fails.client_id(request.scope, {k.decode().lower(): v.decode("latin-1") for k, v in request.scope["headers"]}), "u:" + c["user"]["id"]
    if login_fails.blocked(client, ident): raise ApiError(429, "rate_limit_exceeded", "Too many failed attempts for this account", {"Retry-After": "60"})
    if len(old) > accounts.MAX_PW: raise ApiError(400, "invalid_request_error", "current_password is too long")
    try:
        async with _login_slots: await asyncio.to_thread(accounts.change_password, c["user"]["id"], old, new, c["session"])
    except accounts.AccountError as e:
        if "current password" in str(e): login_fails.record(client, ident); raise ApiError(403, "invalid_credentials", "Current password is wrong")
        raise ApiError(400, "invalid_request_error", str(e))
    return {"object": "session", "password_changed": True, "other_sessions_ended": True}


@app.get("/health")
async def health(request: Request): return {"status": "ok", "service": "aurora-unified", "version": registry.VERSION}


@app.get("/ready")
async def ready(request: Request):
    h = await core_client.core_health(); ok = bool(h)
    # status/core keep their meaning (core AND model server healthy). capabilities is additive: a model-server failure must not
    # read as "calculations unavailable" (Stage B: a GPU failure does not stop CPU-only work).
    live = ok or await core_client.core_live()
    caps = {"calculations": live, "inference": ok}
    return JSONResponse({"status": "ready" if ok else "not_ready", "core": ok, "capabilities": caps, "lane": lane.heavy.stats(),
                         "lanes": {"calc": lane.calc.stats(), "worker": lane.worker.stats(), "worker_gpu": lane.worker_gpu.stats()}}, status_code=200 if ok else 503, headers={} if ok else {"Retry-After": "10"})


@app.get("/v1/models")
async def models(request: Request):
    return {"object": "list", "data": [{"id": m, "object": "model", "created": 0, "owned_by": "aurora"} for m in (*translate.MODEL_IDS, "aurora-embed-m3", "aurora-image", "aurora-video")]}


@app.get("/v1/capabilities")
async def capabilities(request: Request):
    s = await registry.snapshot(); s["lane"] = lane.heavy.stats(); s["lanes"] = {"calc": lane.calc.stats(), "worker": lane.worker.stats(), "worker_gpu": lane.worker_gpu.stats()}
    s["imagens"] = {"ativo": await _img_ok(), "modelo": "aurora-image", "rotas": ["/v1/images/generations", "/v1/images/edits"],
                    "edits": "img2img fotorrealista (FLUX.2 klein 4B; mantém geometria e câmara)", "formato": "openai b64_json"}
    s["videos"] = {"modelo": "aurora-video", "rotas": ["/v1/videos"]}
    return s


async def _img_ok():
    """O serviço de imagens responde? (ligação TCP à porta 8793, sem gerar nada)"""
    import asyncio
    try:
        _, w = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", 8793), 2); w.close(); return True
    except Exception: return False


_GUIA_FERRAMENTAS = ("Uso de ferramentas: se uma das ferramentas disponíveis faz o que o utilizador pede, chama-a já, neste turno, "
    "com os dados que o pedido dá; não peças confirmação nem dados opcionais. Escolhe a ferramenta cujo nome e descrição "
    "correspondem à ação pedida: criar → create_*/gerar; procurar → find_*/search_*; alterar → update_*/editar; calcular → o motor de "
    "cálculo dessa especialidade; estimar custo → estimate_*. Datas relativas (hoje, amanhã) passam-se como estão ou calculadas a partir da data atual. "
    "Só perguntas ao utilizador quando falta um dado obrigatório que nenhuma ferramenta consegue obter.")


@app.post("/v1/chat/completions")
async def chat(request: Request):
    c = _ctx(request); b = await _json(request)
    streaming = b.get("stream", False)
    if not isinstance(streaming, bool):
        raise ApiError(400, "invalid_request_error", "stream must be a boolean")
    options = b.get("stream_options")
    if options is not None and (not streaming or not isinstance(options, dict) or
                                set(options) - {"include_usage"} or
                                not isinstance(options.get("include_usage", False), bool)):
        raise ApiError(400, "invalid_request_error", "Invalid stream_options (only include_usage supported)")
    # Keep the existing authenticated, bounded, Guardian-reviewed JSON inference path.
    # The SSE compatibility response is buffered; this is not token-by-token inference.
    if visao_chat.tem_media(b.get("messages")):   # S11: images/files in chat, native (was a server-side install patch)
        result = await _vision_chat(c, visao_chat.openai, b); p = {"model": "aurora-vision"}; headers = _vision_headers(c)
    else:
        if b.get("tools") and b.get("tool_choice") != "none":   # guia genérico de uso de ferramentas (17/12)
            b = {**b, "messages": [{"role": "system", "content": _GUIA_FERRAMENTAS}] + list(b.get("messages") or [])}
        elif config.PROFISSIONAL:                               # IA profissional geral, sem ferramentas (18/12)
            import profissional; b = profissional.enriquecer(b)
        p = translate.chat_request({**b, "stream": False})
        r = await _core_chat(p, _principal(c), authz.Policy(c["key"]))
        result = translate.chat_response(r.body, p["model"], c["rid"])
        headers = _headers(r, c["rid"])
        aprender_api.guardar(c, p, r.body)   # aprendizagem com pedidos reais (1/10 vai para o exame real)
    if not streaming:
        return JSONResponse(result, headers=headers, media_type="application/json; charset=utf-8")
    from chat_sse import encode_completion
    wire = encode_completion(result, include_usage=bool((options or {}).get("include_usage")))
    # Account actual upstream usage even when the client does not request usage chunks.
    c["sse_accounting"] = (result["usage"]["prompt_tokens"], result["usage"]["completion_tokens"], p["model"], ["chat"])
    headers.update({"Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no",
                    "X-Aurora-Streaming": "buffered-sse"})
    return Response(wire, headers=headers, media_type="text/event-stream; charset=utf-8")


@app.post("/v1/responses")
async def responses(request: Request):
    c = _ctx(request); b = await _json(request); p = translate.responses_request(b)
    r = await _core_chat(p, _principal(c), authz.Policy(c["key"]))
    return JSONResponse(translate.responses_response(r.body, p["model"], c["rid"], b), headers=_headers(r, c["rid"]))


@app.post("/v1/messages")
async def messages(request: Request):
    c = _ctx(request); b = await _json(request)
    if visao_chat.tem_media(b.get("messages")):   # S11: images/documents, native
        return JSONResponse(await _vision_chat(c, visao_chat.anthropic, b), headers=_vision_headers(c))
    p = translate.messages_request(b)
    r = await _core_chat(p, _principal(c), authz.Policy(c["key"]))
    aprender_api.guardar(c, p, r.body)   # aprendizagem com pedidos reais
    return JSONResponse(translate.messages_response(r.body, p["model"], c["rid"]), headers=_headers(r, c["rid"]))


@app.post("/v1/embeddings")
async def embeddings(request: Request):
    c = _ctx(request); b = await _json(request)
    if b.get("model") not in (None, "aurora-embed-m3") and not str(b.get("model")).startswith("text-embedding"): raise ApiError(404, "model_not_found", "Model not found: use aurora-embed-m3")
    if b.get("dimensions") is not None: raise translate.unsupported("dimensions (fixed 1024)")
    inp = b.get("input"); inp = [inp] if isinstance(inp, str) else inp
    if not isinstance(inp, list) or not 1 <= len(inp) <= 64 or not all(isinstance(x, str) and 1 <= len(x) <= 8000 for x in inp):
        raise ApiError(400, "invalid_request_error", "input must be a string or a list of 1..64 non-empty strings (max 8000 chars; token arrays unsupported)")
    fmt = b.get("encoding_format") or "float"
    if fmt not in ("float", "base64"): raise translate.unsupported("encoding_format " + str(fmt))
    authz.Policy(c["key"]).require_model("aurora-embed-m3")
    async with lane.heavy.slot():
        r = await core_client.call("POST", "/v1/embeddings", {"input": inp}, _principal(c))
    if r.status != 200 or not isinstance(r.body, dict): raise ApiError(502, "bad_gateway", "Aurora core error")
    for d in r.body["data"]:
        if fmt == "base64": d["embedding"] = base64.b64encode(struct.pack("<%df" % len(d["embedding"]), *d["embedding"])).decode()
    r.body["model"] = "aurora-embed-m3"
    return JSONResponse(r.body, headers=_headers(r, c["rid"]))


async def _calc(c, b, progress=lambda *a: None):
    if b.get("operation") != "concrete_volume":
        raise ApiError(400, "unsupported_feature", "Unsupported feature: operation (available: concrete_volume; use /v1/aurora/run for tables, science and documents)")
    i = b.get("inputs") or {}
    try: payload = {"area_m2": i["area_m2"], "thickness_cm": i["thickness_cm"], "extra_percent": i.get("extra_percent", 0)}
    except KeyError as e: raise ApiError(400, "invalid_request_error", "Missing input: %s" % e.args[0])
    # Validation levels (plausibility.py): A mathematical and B dimensional (units fixed by the field names) are checked
    # here; the hard bounds are the Core engine contract and are still enforced by the Core (same 400 as before Phase 2).
    # C technical plausibility is a structured WARNING on this typed endpoint, never an error; D/E are not assessed.
    confirm = b.get("confirm_out_of_range") is True          # accepted for compatibility (Gate A); now = warnings acknowledged
    ctx_el = (b.get("context") or {}).get("element") if isinstance(b.get("context"), dict) else None
    vals = {}
    for name, v in payload.items():
        if isinstance(v, bool) or not isinstance(v, (int, float, str)): raise ApiError(400, "invalid_request_error", "Invalid input: " + name)
        try: vals[name] = decimal.Decimal(str(v))
        except decimal.InvalidOperation: raise ApiError(400, "invalid_request_error", "Invalid number for %s (use a plain decimal such as 0.18)" % name)
        if not vals[name].is_finite(): raise ApiError(400, "invalid_request_error", "Invalid number for " + name)
    element = ctx_el if isinstance(ctx_el, str) and ctx_el in plausibility.ELEMENTS else None
    warns = []
    if ctx_el is not None and element is None:
        warns.append({"code": "unknown_context_element", "level": "technical_plausibility", "value": str(ctx_el)[:40],
                      "message": "context.element desconhecido; aplicadas as faixas genéricas", "known": sorted(plausibility.ELEMENTS)})
    async with lane.calc.slot():
        r = await core_client.call("POST", "/v1/compute/concrete-volume", payload, _principal(c))
    if r.status != 200 or not isinstance(r.body, dict): raise ApiError(400, "invalid_request_error", "Invalid inputs for calculation")
    progress(0.95)
    warns += plausibility.assess({"area_m2": vals["area_m2"], "thickness_m": vals["thickness_cm"] / 100, "waste_pct": vals["extra_percent"]}, element)
    exact = plausibility.exact_concrete_volume(vals["area_m2"], vals["thickness_cm"], vals["extra_percent"])
    if not exact:
        warns.append({"code": "result_rounded", "level": "numerical_exactness", "message": "o resultado excede 28 algarismos significativos e foi arredondado pelo motor"})
    return {"object": "aurora.calculation", "operation": "concrete_volume", "result": r.body, "engine": "aurora-core", "core_request_id": r.request_id, "deterministic": True,
            "validation": {"inputs_validated": True, "units": {"area": "m2", "thickness": "cm", "extra": "%"}, "out_of_range_confirmed": confirm,
                           "schema": 2, "element": element, "levels": plausibility.levels([w for w in warns if w["level"] == "technical_plausibility"], exact),
                           "warnings": warns, "warnings_acknowledged": confirm}}


@app.post("/v1/calculations")
async def calculations(request: Request): return await _calc(_ctx(request), await _json(request))


# ---------------------------------------------------------------- files / engines
PDF_MAX = int(os.environ.get("AUA_PDF_MAX") or 40 * 1024 * 1024)


def _load_files(c, body, allow_inline=True):
    out = []
    for f in (body.get("files") or []):
        if not isinstance(f, dict): raise ApiError(400, "invalid_request_error", "Invalid file reference")
        if f.get("file_id"):
            m, raw = filestore.read(c["owner"], f["file_id"]); out.append((m["filename"], raw))
        elif allow_inline and f.get("data_base64"):
            try: raw = base64.b64decode(f["data_base64"], validate=True)
            except (ValueError, TypeError): raise ApiError(400, "invalid_request_error", "Invalid base64")
            lim = PDF_MAX if raw[:5] == b"%PDF-" else config.MAX_FILE   # PDFs grandes são partidos pelo orquestrador
            if not 0 < len(raw) <= lim: raise ApiError(413, "request_too_large", "File too large")
            out.append((os_name(f.get("filename")), raw))
        else: raise ApiError(400, "invalid_request_error", "Each file needs file_id or data_base64")
    if len(out) > 4: raise ApiError(400, "invalid_request_error", "At most 4 files per request")
    return out


def os_name(n): return re.sub(r"[^\w.\- ]", "_", str(n or "upload"))[:100]


KIND_SCOPE = {"pdf": "documents", "csv": "documents", "text": "documents", "image": "vision", "ifc": "plans", "dwg": "plans",
              # leitores de ficheiros (2026-12-06)
              "json": "documents", "xml": "documents", "docx": "documents", "xlsx": "documents", "xls": "documents",
              "image_other": "vision", "dxf": "plans", "rvt": "plans", "rfa": "plans", "nwd": "plans", "nwc": "plans", "dgn": "plans", "ole": "plans"}


async def _orchestrate(c, body, progress=lambda *a: None, force=None):
    voz = None; o = body.get("options") or {}
    if (not force and o.get("voz")) or o.get("falar"):
        authz.Policy(c["key"]).require_extra("voice")   # S8/S10: transcription and speech are a step of their own, checked first
    if not force and o.get("voz"):   # mensagem de voz: transcrever, responder e falar
        body, voz = await extras.voice_in(c, body, filestore)
        if o.get("so_transcrever"):  # a app decide (ex.: «sim, envia» confirma uma ação) antes de perguntar ao modelo
            return {"object": "aurora.voz", "transcricao": voz["texto"], "lingua": voz["lingua"]}
    falar = voz["lingua"] if voz else o.get("falar")
    res = await _orchestrate_run(c, body, progress, force)
    if falar and isinstance(res, dict):
        if voz: res["transcricao"], res["lingua_voz"] = voz["texto"], voz["lingua"]
        a = await extras.tts(res.get("answer") or "", falar if isinstance(falar, str) else "pt")
        if a: res["audio"] = a
    return res


async def _orchestrate_run(c, body, progress=lambda *a: None, force=None):
    if not force:   # vídeo, 3D e pesquisa web (extras.py): fora do caminho medido do orquestrador
        policy = authz.Policy(c["key"])       # F03 also for the extras path: run.chat only uses models the key may use
        mk = lambda: orchestrator.Run(c["owner"], _principal(c), policy, c["key"].get("max_steps", config.DEFAULT_MAX_STEPS), progress)
        r = await extras.maybe(c, body, mk, filestore)
        if r is not None: return r
    req, fl, policy = _prepare_run(c, body, force)
    run = orchestrator.Run(c["owner"], _principal(c), policy, min(int(req["options"].get("max_steps", c["key"].get("max_steps", config.DEFAULT_MAX_STEPS))), c["key"].get("max_steps", config.DEFAULT_MAX_STEPS)), progress)
    res = await orchestrator.execute(run, req, fl); progress(0.98)
    if req["options"].get("web") and not extras.WEB_ON and isinstance(res, dict):   # F2-D7: never pretend a search happened
        res.setdefault("limitations", []).append("Pesquisa na internet desativada neste servidor: a resposta não usa fontes da internet.")
    return res


def _prepare_run(c, body, force=None):
    """Load files, check their scopes and authorise the exact chain that will run (F03). Returns (req, files, policy)."""
    fl = _load_files(c, body)
    for n, raw in fl:
        k = orchestrator.kind_of(n, raw)
        if k == "unknown": raise ApiError(400, "invalid_request_error", "Unsupported file type: " + n)
        if KIND_SCOPE[k] not in c["key"]["scopes"]: raise ApiError(403, "permission_denied", "Key lacks permission for " + k + " files")
    req = {"input": body.get("input") or body.get("question") or "", "options": dict(body.get("options") or {})}
    if not isinstance(req["input"], str): raise ApiError(400, "invalid_request_error", "input must be a string")
    if force: req["options"]["engines"] = list(force)    # F03: a forced chain (e.g. /v1/images/analyze) cannot be replaced by the client
    asked = req["options"].get("engines")
    if asked is not None and not isinstance(asked, list): raise ApiError(400, "invalid_request_error", "options.engines must be a list")
    chain = list(asked) if isinstance(asked, list) else orchestrator.plan(req["input"][:config.entrada_max()], [orchestrator.kind_of(n, b) for n, b in fl], req["options"])
    policy = authz.Policy(c["key"])
    policy.require_chain(chain)                  # F03: every step needs its own scope/engine (orchestrate does not grant them)
    req["options"]["engines"] = chain            # pin the exact chain that was authorised
    if not req["input"].strip() and not fl: raise ApiError(400, "invalid_request_error", "input or files required")
    return req, fl, policy


@app.post("/v1/files")
async def upload(request: Request):
    c = _ctx(request); ct = c["ctype"]
    if is_multipart(ct):
        fields, fl = filestore.parse_multipart(ct, await request.body())
        if "file" not in fl: raise ApiError(400, "invalid_request_error", "Missing 'file' part")
        name, raw = fl["file"]; purpose = fields.get("purpose", "user_data")
    else:
        b = await _json(request)
        try: raw = base64.b64decode(b["data_base64"], validate=True); name = b["filename"]
        except (KeyError, ValueError, TypeError): raise ApiError(400, "invalid_request_error", "Provide multipart 'file' or JSON {filename, data_base64}")
        purpose = b.get("purpose", "user_data")
    return JSONResponse(filestore.put(c["owner"], name, raw, str(purpose)[:40]))


@app.get("/v1/files")
async def list_files(request: Request): return {"object": "list", "data": filestore.listing(_ctx(request)["owner"])}


@app.get("/v1/files/{fid}")
async def get_file(fid: str, request: Request): return filestore.info(_ctx(request)["owner"], fid)


@app.get("/v1/files/{fid}/content")
async def file_content(fid: str, request: Request):
    m, raw = filestore.read(_ctx(request)["owner"], fid)
    return Response(raw, media_type="application/octet-stream", headers={"Content-Disposition": 'attachment; filename="%s"' % m["filename"]})


_VID = re.compile(r"^[0-9a-f]{32}$")


@app.get("/v1/aurora/videos/{vid}")
async def video_estado(vid: str, request: Request):
    _ctx(request)
    if not _VID.match(vid): raise ApiError(404, "not_found", "Unknown video")
    code, d = await asyncio.to_thread(extras.video_estado_sync, vid)
    if code == 404: raise ApiError(404, "not_found", "Unknown video")
    return d


@app.get("/v1/aurora/videos/{vid}/content")
async def video_mp4(vid: str, request: Request):
    """Sem chave: o id (128 bits aleatórios, válido 24 h) é o próprio acesso, para o <video> da app o poder tocar."""
    if not _VID.match(vid): raise ApiError(404, "not_found", "Unknown video")
    try: raw = await asyncio.to_thread(extras.video_mp4_sync, vid)
    except Exception: raise ApiError(404, "not_found", "Video not ready")
    return Response(raw, media_type="video/mp4", headers={"Content-Disposition": 'inline; filename="aurora-%s.mp4"' % vid[:8], "Cache-Control": "private, max-age=86400"})


@app.get("/v1/aurora/modelos3d/{mid}/content")
async def modelo3d_glb(mid: str, request: Request):
    """Sem chave: o id (128 bits aleatórios, válido 24 h) é o próprio acesso, para o visualizador 3D da app o abrir."""
    if not _VID.match(mid): raise ApiError(404, "not_found", "Unknown model")
    try: raw = await asyncio.to_thread(extras.modelo3d_sync, mid)
    except Exception: raise ApiError(404, "not_found", "Model not found")
    return Response(raw, media_type="model/gltf-binary", headers={"Content-Disposition": 'inline; filename="aurora-3d-%s.glb"' % mid[:8], "Cache-Control": "private, max-age=86400", "Access-Control-Allow-Origin": "*"})


@app.delete("/v1/files/{fid}")
async def del_file(fid: str, request: Request): return filestore.delete(_ctx(request)["owner"], fid)


@app.post("/v1/documents/analyze")
async def documents(request: Request):
    c = _ctx(request); b = await _json(request)
    if not b.get("files"): raise ApiError(400, "invalid_request_error", "files is required")
    return await _orchestrate(c, b)


@app.post("/v1/images/analyze")
async def images(request: Request):
    c = _ctx(request); b = await _json(request)
    if not b.get("files"): raise ApiError(400, "invalid_request_error", "files is required")
    return await _orchestrate(c, b, force=["image"])


# ---------------------------------------------------------------- imagens (formato OpenAI; motor local Z-Image-Turbo)
def _tamanho(v):
    try: w, h = [int(x) for x in str(v or "").lower().split("x")]; return w, h
    except Exception: return None, None


async def _img_servico(rota, dados):
    import httpx
    await lane.media_espera()   # conversa e ConstruPilot primeiro
    async with httpx.AsyncClient(timeout=600) as cli:
        r = await cli.post("http://127.0.0.1:8793/" + rota, json=dados)
    try: j = r.json()
    except ValueError: j = {}
    if r.status_code != 200 or not j.get("base64"):
        raise ApiError(503 if r.status_code == 503 else 502, "engine_unavailable", "Image engine: " + str(j.get("erro") or r.status_code)[:160])
    return {"created": int(time.time()), "data": [{"b64_json": j["base64"], "revised_prompt": dados.get("prompt", "")}],
            "model": "aurora-image", "output_format": "jpeg"}


@app.post("/v1/images/generations")
async def images_generations(request: Request):
    _ctx(request); b = await _json(request)
    p = str(b.get("prompt") or "").strip()
    if not p: raise ApiError(400, "invalid_request_error", "prompt is required")
    w, h = _tamanho(b.get("size") or "1024x1024")
    return JSONResponse(await _img_servico("gerar", {"prompt": p, "largura": w or 1024, "altura": h or 1024}))


@app.post("/v1/images/edits")
async def images_edits(request: Request):
    c = _ctx(request); ct = c["ctype"]
    if ct.startswith("multipart/form-data"):
        fields, fl = filestore.parse_multipart(ct, await request.body())
        img = fl.get("image") or fl.get("image[]")
        if not img: raise ApiError(400, "invalid_request_error", "Missing 'image' part")
        raw = img[1]; b = fields
    else:
        b = await _json(request)
        try: raw = base64.b64decode(b.get("image_base64") or b.get("image") or "", validate=True)
        except (ValueError, TypeError): raise ApiError(400, "invalid_request_error", "Invalid base64 image")
    if not raw or len(raw) > 20 * 1024 * 1024: raise ApiError(413, "request_too_large", "Image missing or larger than 20 MB")
    p = str(b.get("prompt") or "").strip()
    if not p: raise ApiError(400, "invalid_request_error", "prompt is required")
    w, h = _tamanho(b.get("size"))
    try: forca = float(b.get("strength") or 0.55)
    except ValueError: forca = 0.55
    return JSONResponse(await _img_servico("editar", {"prompt": p, "imagem_base64": base64.b64encode(raw).decode(), "largura": w, "altura": h, "forca": forca}))


_PLANTAS_SEM = None
def _leitor_plantas():
    import importlib.util as _u
    sp = _u.spec_from_file_location("aurora_leitor_plantas", "/opt/aurora-plantas/leitor.py"); m = _u.module_from_spec(sp); sp.loader.exec_module(m); return m


@app.post("/v1/plans/read")
async def plans_read(request: Request):
    """Leitura de plantas: {"file": {"filename", "data_base64"}, "pages": [1, 2] opcional}. Devolve uma leitura validada por página."""
    global _PLANTAS_SEM
    import asyncio as _aio, base64 as _b64, tempfile as _tf, os as _os, time as _t
    c = _ctx(request); b = await _json(request); f = b.get("file") or {}
    if not f.get("data_base64"): raise ApiError(400, "invalid_request_error", "file.data_base64 is required")
    nome = str(f.get("filename") or "planta.pdf"); ext = _os.path.splitext(nome)[1].lower() or ".pdf"
    if ext not in (".pdf", ".png", ".jpg", ".jpeg", ".webp", ".dxf"): raise ApiError(400, "invalid_request_error", "only PDF, image or DXF files")
    try: raw = _b64.b64decode(f["data_base64"], validate=False)
    except Exception: raise ApiError(400, "invalid_request_error", "invalid base64")
    if len(raw) > 60_000_000: raise ApiError(413, "invalid_request_error", "file too large")
    pags = b.get("pages")
    if _PLANTAS_SEM is None: _PLANTAS_SEM = _aio.Semaphore(1)
    t0 = _t.time()
    with _tf.TemporaryDirectory() as d:
        p = _os.path.join(d, "f" + ext); open(p, "wb").write(raw)
        def run():
            L = _leitor_plantas(); import pymupdf
            if ext == ".dxf": return [L.ler_dxf(p)], 1
            doc = pymupdf.open("pdf", pymupdf.open(p).convert_to_pdf()) if ext != ".pdf" else pymupdf.open(p)
            idx = [int(x) - 1 for x in pags] if isinstance(pags, list) and pags else list(range(len(doc)))
            idx = [i for i in idx if 0 <= i < len(doc)][:60]
            return [L.ler_pagina(doc, i) for i in idx], len(doc)
        async with _PLANTAS_SEM:
            paginas, total = await _aio.to_thread(run)
    return JSONResponse({"object": "plans.reading", "model": "aurora-plantas-v4", "filename": nome, "page_count": total,
                         "pages": paginas, "seconds": round(_t.time() - t0, 1),
                         "rules": "Valores transcritos do texto do PDF/DXF (fonte=texto_pdf/texto_dxf). Páginas sem texto: só se entregam valores lidos igual pelo OCR e pela visão (fonte=imagem); o resto vai para ilegivel (a confirmar). Nenhum cálculo."},
                        headers={"X-Request-Id": c["rid"]})


@app.post("/v1/aurora/run")
async def aurora_run(request: Request): return await _orchestrate(_ctx(request), await _json(request))


# Aurora Omega EXPERIMENTAL pipeline (omega_pipeline.py). Off unless AUA_EXPERIMENTAL_API=1: then the route does not exist
# (404). Not part of the commercial API; every response says experimental and carries result_class/downstream_allowed.
EXPERIMENTAL_API = os.environ.get("AUA_EXPERIMENTAL_API") == "1"
if EXPERIMENTAL_API:
    import omega_pipeline
    _omega_ledger = omega_pipeline.Ledger(config.DATA / "omega")
    ROUTES[("POST", "/v1/experimental/run")] = "calc"

    @app.post("/v1/experimental/run")
    async def experimental_run(request: Request):
        c, b = _ctx(request), await _json(request)
        async with lane.calc.slot():           # bounded like /v1/calculations; heavy layouts are capped by the engine (MAX_WORK)
            return JSONResponse(await asyncio.to_thread(omega_pipeline.run, b, c["key"], c["owner"], _omega_ledger))


@app.post("/v1/aurora/memory")
async def memory(request: Request):
    c = _ctx(request); b = await _json(request)
    act = b.get("action")
    if act not in ("put", "list", "delete", "search", "recall"): raise ApiError(400, "invalid_request_error", "action must be put|list|delete|search|recall")
    async with lane.worker.slot():
        return await worker_client.run("memory", owner=c["owner"], action=act, name=b.get("name"), text=b.get("text"), query=b.get("query"), limit=b.get("limit", 3))



@contextlib.asynccontextmanager
async def _core_stream(payload, principal, c):
    """Streaming counterpart of _core_chat: same model authorisation (F03) and gateway lane, held until the stream closes."""
    authz.Policy(c["key"]).require_model(payload.get("model"))
    async with lane.heavy.slot():
        async with core_client.stream("/v1/core/chat/stream", payload, principal) as frames:
            yield frames


def _conv_task_done(c):
    kid = c["key"]["id"]
    def done(t):
        r = t.get("result") if isinstance(t.get("result"), dict) else {}
        u = r.get("usage") or {}; m = r.get("meta") or {}
        ledger.record(key=kid, method="TASK", path="/v1/tasks:conversation", status=200 if t["status"] == "completed" else 500, model=m.get("model") or "",
                      engines=["chat"], tin=int(u.get("prompt_tokens", u.get("input_tokens", 0)) or 0), tout=int(u.get("completion_tokens", u.get("output_tokens", 0)) or 0), rid=t["id"][-8:])
    return done


async def _conv_memory(c, **kw):
    """Personal memory for conversations: the same per-owner store and worker lane as /v1/aurora/memory."""
    async with lane.worker.slot():
        return await worker_client.run("memory", owner=c["owner"], **kw)


conversations.register(app, ROUTES, DYN, {"ctx": _ctx, "json": _json, "core_chat": lambda p, pr, c: _core_chat(p, pr, authz.Policy(c["key"])), "principal": _principal,
                                          "orchestrate": lambda c, b: _orchestrate(c, b), "task_done": _conv_task_done,
                                          "core_stream": _core_stream, "memory": _conv_memory})

# ---------------------------------------------------------------- tasks
@app.post("/v1/tasks")
async def create_task(request: Request):
    c = _ctx(request); b = await _json(request)
    kind, inp = b.get("type"), b.get("input") or {}
    need = {"calculation": "calc", "chat": "chat", "orchestrate": "orchestrate", "document": "documents", "image": "vision"}.get(kind)
    if need and need not in c["key"]["scopes"]: raise ApiError(403, "permission_denied", "Key lacks required permission")
    if kind == "calculation": factory = lambda pr: _calc(c, inp, pr)
    elif kind == "chat":
        p = translate.chat_request(inp)
        async def factory(pr):
            r = await _core_chat(p, _principal(c), authz.Policy(c["key"])); pr(0.95); return translate.chat_response(r.body, p["model"], c["rid"])
    elif kind in ("orchestrate", "document", "image"):
        force = ["image"] if kind == "image" else None
        o = inp.get("options") if isinstance(inp.get("options"), dict) else {}
        if (not force and o.get("voz")) or o.get("falar"): authz.Policy(c["key"]).require_extra("voice")
        # fail fast, before queuing: extras requests (video, 3D, image, web, phone agent) get the same up-front decision as
        # on /v1/aurora/run (extras.authorize, S10); everything else gets files, scopes and the whole chain (F03).
        # A voice request is transcribed only when the task runs; extras.maybe decides again on the transcribed request.
        if force or extras.authorize(c, inp, filestore) is None:
            _prepare_run(c, inp, force)
        factory = lambda pr: _orchestrate(c, inp, pr, ["image"] if kind == "image" else None)
    else: raise ApiError(400, "unsupported_feature", "Unsupported feature: task type (available: calculation, chat, orchestrate, document, image)")
    kid = c["key"]["id"]
    def done(t):
        r = t.get("result") if isinstance(t.get("result"), dict) else {}
        u = r.get("usage") or {}; plan = r.get("plan") if isinstance(r.get("plan"), list) else ([ROUTE_ENGINE.get("/v1/chat/completions")] if kind == "chat" else [])
        ledger.record(key=kid, method="TASK", path="/v1/tasks:" + str(kind), status=200 if t["status"] == "completed" else 500,
                      model=r.get("model") or "", engines=list(dict.fromkeys(str(x).split(":")[0] for x in plan if x)) or (["concrete"] if kind == "calculation" else []),
                      tin=int(u.get("prompt_tokens", u.get("input_tokens", 0)) or 0), tout=int(u.get("completion_tokens", u.get("output_tokens", 0)) or 0), rid=t["id"][-8:])
    t = tasks.create(c["owner"], kind, factory, key_id=kid, on_done=done)
    return JSONResponse(tasks.view(t), status_code=202, headers={"Location": "/v1/tasks/" + t["id"]})


@app.get("/v1/tasks/{tid}")
async def get_task(tid: str, request: Request): return tasks.view(tasks.get(_ctx(request)["owner"], tid))


@app.delete("/v1/tasks/{tid}")
async def del_task(tid: str, request: Request): return tasks.view(tasks.cancel(_ctx(request)["owner"], tid))


# ---------------------------------------------------------------- admin support: heartbeat + control channel (file based, no network surface)
def _cancel_key(kid):
    n = tasks.cancel_key(kid)
    for r in [r for r in _running.values() if r["key"] == kid and r["path"] != "?"]:
        r["task"].cancel(); n += 1
    return n


async def _heartbeat():
    now = time.monotonic(); per = defaultdict(int)
    for r in _running.values(): per[r["key"]] += 1
    snap = {"pid": os.getpid(), "version": registry.VERSION, "started": STARTED, "ts": int(time.time()), "features": FEATURES, "inflight": dict(per),
            "requests_running": [{"key": r["key"], "path": r["path"], "age_s": int(now - r["t0"])} for r in _running.values() if not r["light"]][:50],
            "tasks": tasks.running_for(), "lane": lane.heavy.stats()}
    tmp = HEARTBEAT.with_suffix(".tmp"); config.DATA.mkdir(parents=True, exist_ok=True)
    tmp.write_text(json.dumps(snap), encoding="utf-8")
    for delay in (0.025, 0.05, 0.1, None):
        try:
            os.replace(tmp, HEARTBEAT)
            break
        except PermissionError as exc:
            # A Windows reader can briefly block replacement of the previous snapshot.
            if delay is None or getattr(exc, "winerror", None) not in (5, 32, 33):
                raise
            await asyncio.sleep(delay)


_MAINT = {"on": False, "message": ""}


def _control():
    try:
        mf = CONTROL / "maintenance.json"
        d = json.loads(mf.read_text(encoding="utf-8")) if mf.exists() else {}
        _MAINT["on"] = bool(d.get("on")); _MAINT["message"] = str(d.get("message", ""))[:200]
    except (OSError, ValueError): pass
    try: files = sorted(CONTROL.glob("cancel-*.json"))[:20]
    except OSError: return
    for f in files:
        try: op = json.loads(f.read_text(encoding="utf-8")); n = _cancel_key(str(op.get("key", ""))) if op.get("op") == "cancel_key" else 0
        except (OSError, ValueError): n = -1
        try:
            f.with_suffix(".done").write_text(json.dumps({"cancelled": n, "ts": int(time.time())}), encoding="utf-8"); f.unlink()
        except OSError: pass
    try:
        for f in CONTROL.glob("*.done"):
            if time.time() - f.stat().st_mtime > 300: f.unlink()
    except OSError: pass


async def _background():
    while True:
        try: _control(); await _heartbeat()
        except Exception: log.exception("background tick failed")
        await asyncio.sleep(1)


@app.on_event("startup")
async def _start(): asyncio.ensure_future(_background())


@app.post("/v1/aurora/screen")
async def aurora_screen(request: Request):
    """Lê uma captura de ecrã com o GUI-Owl-1.5-8B: descreve e devolve onde clicar (coordenadas 0-1000)."""
    import asyncio, orchestrator
    b = await _json(request)
    img = str(b.get("image_base64") or "")
    if img.startswith("data:"): img = img.split(",", 1)[-1]
    if not img: raise ApiError(400, "invalid_request_error", "image_base64 is required")
    try: base64.b64decode(img[:4000] + "=" * (-len(img[:4000]) % 4))
    except Exception: raise ApiError(400, "invalid_request_error", "Invalid base64 data")
    q = str(b.get("question") or "Descreve o ecrã e diz onde clicar para continuar.")[:2000]
    try: d = await asyncio.to_thread(orchestrator._visao_post, "/ecra", {"imagem_base64": img, "pergunta": q}, 180)
    except Exception: raise ApiError(503, "engine_unavailable", "Leitor de ecrã indisponível neste momento", {"Retry-After": "30"})
    if d.get("erro"): raise ApiError(503, "engine_unavailable", "Leitor de ecrã: " + str(d["erro"])[:120], {"Retry-After": "30"})
    return {"object": "aurora.screen", "answer": d.get("resposta", ""), "model": d.get("motor"), "coordinates": "0-1000", "seconds": d.get("tempo_s")}


@app.post("/v1/aurora/mcp/test")
async def aurora_mcp_test(request: Request):
    """Testa um conector MCP do utilizador: devolve o nome do servidor e as ferramentas (não guarda nada no servidor)."""
    import mcp_cliente as M
    b = await _json(request)
    try:
        se = M.Sessao(b.get("url"), b.get("token")); nome = await se.abrir(); tools = await se.ferramentas(); await se.fechar()
    except M.ErroMCP as e: raise ApiError(400, "connector_error", "Conector: " + str(e))
    except Exception as e: raise ApiError(502, "connector_error", "Conector: não respondeu (%s)" % type(e).__name__)
    return {"object": "aurora.mcp", "server": nome, "tools": [{"name": x["name"], "description": str(x.get("description") or "")[:200],
            "read_only": bool((x.get("annotations") or {}).get("readOnlyHint"))} for x in tools]}


@app.post("/v1/aurora/code")
async def aurora_code(request: Request):
    """Corre Python 3 na sandbox (sem rede, sistema só de leitura, limites de tempo/memória). Devolve saída e ficheiros criados."""
    import asyncio, sandbox
    b = await _json(request)
    code = b.get("code")
    if not isinstance(code, str) or not code.strip(): raise ApiError(400, "invalid_request_error", "code is required")
    if len(code) > 200000: raise ApiError(413, "request_too_large", "code too large")
    if str(b.get("language") or "python").lower() not in ("python", "python3", "py"): raise ApiError(400, "unsupported_feature", "Only Python is supported")
    async with lane.worker.slot():
        r = await asyncio.to_thread(sandbox.correr, code, b.get("timeout_s") or 30, str(b.get("stdin") or "")[:100000])
    return {"object": "aurora.code", **r}


# ---------------------------------------------------------------- vídeos (formato OpenAI /v1/videos; motor local Wan 2.2)
_VEST = {"fila": "queued", "a_gerar": "in_progress", "pronto": "completed", "erro": "failed"}


def _video_obj(vid, d, extra=None):
    st = _VEST.get(d.get("estado"), "queued")
    o = {"id": "video_" + vid, "object": "video", "model": "aurora-video", "status": st, "progress": int(round(100 * float(d.get("progresso") or (1 if st == "completed" else 0)))),
         "created_at": int(d.get("criado") or time.time()), **(extra or {})}
    if st == "failed": o["error"] = {"code": "video_generation_failed", "message": str(d.get("erro") or "falhou")[:200]}
    return o


@app.post("/v1/videos")
async def videos_create(request: Request):
    c = _ctx(request); ct = c["ctype"]; img = None; fl = {}
    if ct.startswith("multipart/form-data"):
        b, fl = filestore.parse_multipart(ct, await request.body())
        ref = fl.get("input_reference")
        if ref: img = base64.b64encode(ref[1]).decode()
    else:
        b = await _json(request); img = b.get("image_base64") or None
    if fl.get("layout_video") or b.get("layout_video_base64") or str(b.get("model") or "") == "aurora-arch-l2r":
        return await _videos_l2r(b, fl, img)
    p = str(b.get("prompt") or "").strip()
    if not p: raise ApiError(400, "invalid_request_error", "prompt is required")
    try: seg = max(4, min(int(float(b.get("seconds") or 5)), 60))
    except (TypeError, ValueError): raise ApiError(400, "invalid_request_error", "seconds must be a number")
    w, h = _tamanho(b.get("size") or "1280x720")
    formato = "quadrado" if not w or w == h else ("paisagem" if w > h else "retrato")
    corpo = {"prompt": p[:1500], "segundos": seg, "formato": formato, **({"imagem_b64": img} if img else {})}
    try: r = await asyncio.to_thread(extras._vidgen_sync, corpo)
    except Exception: raise ApiError(503, "engine_unavailable", "Video engine unavailable", {"Retry-After": "60"})
    if not r.get("id"): raise ApiError(502, "engine_unavailable", "Video engine: " + str(r.get("erro") or "erro")[:160])
    return _video_obj(r["id"], {"estado": "fila"}, {"seconds": str(seg), "size": "%sx%s" % (w or 960, h or 960), "estimated_seconds": r.get("estimativa_s")})


def _vid_id(video_id):
    if not video_id.startswith("video_") or not _VID.match(video_id[6:]): raise ApiError(404, "not_found", "Unknown video")
    return video_id[6:]


@app.get("/v1/videos/{video_id}")
async def videos_get(video_id: str, request: Request):
    _ctx(request); vid = _vid_id(video_id)
    try:
        c2, raw, _ = await asyncio.to_thread(_l2r_sync, "GET", "/estado/" + vid, None, 20)
        if c2 == 200: return _video_obj(vid, json.loads(raw), {"model": "aurora-arch-l2r"})
    except Exception: pass
    code, d = await asyncio.to_thread(extras.video_estado_sync, vid)
    if code == 404: raise ApiError(404, "not_found", "Unknown video")
    return _video_obj(vid, d)


@app.get("/v1/videos/{video_id}/content")
async def videos_content(video_id: str, request: Request):
    _ctx(request); vid = _vid_id(video_id)
    try:
        c2, raw2, ct2 = await asyncio.to_thread(_l2r_sync, "GET", "/video/" + vid, None, 120)
        if c2 == 200 and ct2.startswith("video/"):
            return Response(raw2, media_type="video/mp4", headers={"Content-Disposition": 'attachment; filename="%s.mp4"' % video_id})
    except Exception: pass
    try: raw = await asyncio.to_thread(extras.video_mp4_sync, vid)
    except Exception: raise ApiError(404, "not_found", "Video not ready")
    return Response(raw, media_type="video/mp4", headers={"Content-Disposition": 'attachment; filename="%s.mp4"' % video_id})


# ---------------------------------------------------------------- vídeo fotorrealista a partir do layout 3D (LTX-2.5 + Layout to Render)
L2R = "http://127.0.0.1:8795"


def _l2r_sync(metodo, rota, corpo=None, timeout=60):
    import urllib.request, urllib.error
    rq = urllib.request.Request(L2R + rota, data=None if corpo is None else json.dumps(corpo).encode(), headers={"Content-Type": "application/json"}, method=metodo)
    try:
        with urllib.request.urlopen(rq, timeout=timeout) as r: return r.status, r.read(), r.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e: return e.code, e.read(), ""


async def _videos_l2r(b, fl, img):
    p = str(b.get("prompt") or "").strip()
    if not p: raise ApiError(400, "invalid_request_error", "prompt is required")
    if fl.get("layout_video"): lay = base64.b64encode(fl["layout_video"][1]).decode()
    elif b.get("layout_video_base64"): lay = str(b["layout_video_base64"])
    else: raise ApiError(400, "invalid_request_error", "layout_video (mp4 from the 3D editor) is required for aurora-arch-l2r")
    f0 = fl.get("first_frame")
    f0 = base64.b64encode(f0[1]).decode() if f0 else (b.get("first_frame_base64") or img)
    w, h = _tamanho(b.get("size") or "1280x704")
    formato = "quadrado" if not w or w == h else ("paisagem" if w > h else "retrato")
    corpo = {"prompt": p[:1500], "layout_b64": lay, "formato": formato, **({"frame0_b64": f0} if f0 else {}), **({"seed": int(b["seed"])} if str(b.get("seed") or "").isdigit() else {})}
    try: code, raw, _ = await asyncio.to_thread(_l2r_sync, "POST", "/gerar", corpo, 120)
    except Exception: raise ApiError(503, "engine_unavailable", "Layout-to-render engine unavailable", {"Retry-After": "60"})
    try: r = json.loads(raw)
    except ValueError: r = {}
    if code != 200 or not r.get("id"): raise ApiError(503 if code == 503 else 502, "engine_unavailable", "Layout-to-render: " + str(r.get("erro") or code)[:160])
    tam = {"paisagem": "1280x704", "retrato": "704x1280", "quadrado": "960x960"}[formato]
    return _video_obj(r["id"], {"estado": "fila"}, {"model": "aurora-arch-l2r", "seconds": "5", "size": tam, "estimated_seconds": r.get("estimativa_s")})

# ---------------------------------------------------------------- voz da Aurora (Sofia em pt, Piper nas outras línguas)
from starlette.requests import Request as _VozReq
from starlette.responses import Response as _VozResp, JSONResponse as _VozJson


@app.post("/v1/audio/speech")
async def audio_speech(request: _VozReq):
    """Compatível com a API de voz OpenAI: {"input": texto, "lingua"|"language": "pt"} -> áudio ogg/opus (ou wav)."""
    import base64 as _b64
    try: b = await request.json()
    except Exception: b = {}
    texto = str((b or {}).get("input") or "")[:4000]
    if not texto.strip():
        return _VozJson({"error": {"type": "invalid_request", "message": "input em falta"}}, status_code=400)
    lang = str(b.get("lingua") or b.get("language") or "pt")[:5]
    r = await extras.tts(texto, lang)
    if not r:
        return _VozJson({"error": {"type": "tts_unavailable", "message": "voz indisponível"}}, status_code=503)
    return _VozResp(content=_b64.b64decode(r["base64"]), media_type="audio/ogg" if r["formato"] == "ogg" else "audio/wav")
