"""Aurora Unified API gateway: the only remote entry. Auth -> per-key limits -> core (Guardian, shared fair queue) / worker engines."""
import asyncio, base64, hashlib, json, logging, logging.handlers, os, re, secrets, struct, time, uuid
from collections import defaultdict, deque
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
import usage as usagemod, aua_defs
import config, keystore, core_client, lane, registry, tasks, translate, files as filestore, orchestrator, worker_client, extras, visao_chat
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
          ("POST", "/v1/aurora/run"): "orchestrate", ("POST", "/v1/aurora/memory"): "memory"}
DYN = [(re.compile(r"^/v1/tasks/task_[0-9a-f]{20}$"), ("GET", "DELETE"), "chat"),
       (re.compile(r"^/v1/files/file-[0-9a-f]{24}(/content)?$"), ("GET", "DELETE"), "files"),
       (re.compile(r"^/v1/aurora/videos/[0-9a-f]{32}$"), ("GET",), "orchestrate")]
_VIDEO_MP4 = re.compile(r"^/v1/aurora/videos/[0-9a-f]{32}/content$")   # o id aleatório (24 h) é o acesso: o <video> não envia a chave
UPLOAD = {"/v1/files", "/v1/documents/analyze", "/v1/images/analyze", "/v1/aurora/run", "/v1/tasks"}
LIGHT = {"/health", "/ready", "/v1/models", "/v1/capabilities"}
_fail, _hits, _turns, _inflight = deque(), defaultdict(deque), {}, defaultdict(int)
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
        if method == "GET" and _VIDEO_MP4.match(path): return await self.app(scope, receive, send)
        hdr = {k.decode().lower(): v.decode("latin-1") for k, v in scope["headers"]}
        a = hdr.get("authorization", ""); tok = a[7:].strip() if a[:7].lower() == "bearer " else hdr.get("x-api-key", "").strip()
        now = time.time()
        while _fail and now - _fail[0] > 60: _fail.popleft()
        if len(_fail) >= config.FAIL_LIMIT:
            return await _send(send, ApiError(429, "rate_limit_exceeded", "Too many failed attempts", {"Retry-After": "60"}), path, rid)
        key, why = keystore.lookup(tok)
        t_in = time.monotonic(); who = ""; light = path in LIGHT or method in ("GET", "DELETE")
        route = (method, path); scope_needed, known = ROUTES.get(route), route in ROUTES
        if not known:
            for rx, methods, sc in DYN:
                if rx.match(path) and method in methods: known, scope_needed = True, sc
        npath = path if route in ROUTES else (re.sub(r"(?:file-|task_)[0-9a-f]{20,}", "{id}", path) if known else "?")
        async def _rj(e):                          # reject + account (metadata only)
            ledger.record(key=who, method=method, path=npath, status=e.status, ms=int((time.monotonic() - t_in) * 1000), rej=e.code, rid=rid, light=light)
            await _send(send, e, path, rid)
        if why == "invalid":
            _fail.append(now)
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
            if _inflight[kid] >= key.get("max_conc", config.DEFAULT_MAX_CONC):
                return await _rj(ApiError(429, "rate_limit_exceeded", "Too many concurrent requests for this key", {"Retry-After": "2"}))
        body = b""
        if method == "POST":
            limit = config.MAX_UPLOAD if path in UPLOAD else config.MAX_BODY
            try: cl = int(hdr.get("content-length", "0"))
            except ValueError: cl = 0
            if cl > limit: return await _rj(ApiError(413, "request_too_large", "Request body too large"))
            end = time.monotonic() + (30 if path in UPLOAD else 10)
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
        status = [0]; cap = [bytearray(), False]
        async def snd(m):
            if m["type"] == "http.response.body" and cap[1] and len(cap[0]) < 2_500_000: cap[0] += m.get("body", b"")
            if m["type"] == "http.response.start":
                status[0] = m["status"]; m = dict(m); cap[1] = m["status"] == 200 and path in CAPTURE and "sse_accounting" not in scope["aua"]
                extra = [(b"x-request-id", rid.encode()), (b"x-aurora-gateway", registry.VERSION.encode())]
                if scope["aua"]["turn"]: extra.append((b"x-aurora-turn", scope["aua"]["turn"].encode()))
                m["headers"] = list(m["headers"]) + extra
            await send(m)
        t0 = time.monotonic()
        if not light: _inflight[kid] += 1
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
        tin, tout, mdl, engs = scope["aua"].get("sse_accounting") or (_extract(bytes(cap[0])) if cap[0] else (0, 0, "", []))
        st = status[0]; rj = "permission_denied" if st in (401, 403) else ("rate_limited" if st == 429 else "")
        ledger.record(key=kid, method=method, path=npath, status=st, ms=int((time.monotonic() - t0) * 1000), model=mdl, engines=engs or ([ROUTE_ENGINE[path]] if st == 200 and path in ROUTE_ENGINE else []),
                      tin=tin, tout=tout, rej=rj, rid=rid, light=light)
        log.info("rid=%s key=%s %s %s -> %s %.2fs", rid, kid, method, npath, st, time.monotonic() - t0)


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


async def _core_chat(payload, principal):
    async with lane.heavy.slot():
        r = await core_client.call("POST", "/v1/chat/completions", payload, principal)
    if r.status != 200 or not isinstance(r.body, dict):
        code = 400 if 400 <= r.status < 500 else 502
        raise ApiError(code, "invalid_request_error" if code == 400 else "bad_gateway", "Request rejected by Aurora core" if code == 400 else "Aurora core error")
    return r


def _headers(r, rid):
    return {"X-Aurora-Core-Request-Id": r.request_id, "X-Aurora-Guardian": r.guardian,
            "X-Aurora-Components": "gateway,core-guardian,core-chat,ollama", "X-Aurora-Trace": rid}


@app.get("/health")
async def health(request: Request): return {"status": "ok", "service": "aurora-unified", "version": registry.VERSION}


@app.get("/ready")
async def ready(request: Request):
    h = await core_client.core_health(); ok = bool(h)
    return JSONResponse({"status": "ready" if ok else "not_ready", "core": ok, "lane": lane.heavy.stats()}, status_code=200 if ok else 503, headers={} if ok else {"Retry-After": "10"})


@app.get("/v1/models")
async def models(request: Request):
    return {"object": "list", "data": [{"id": m, "object": "model", "created": 0, "owned_by": "aurora"} for m in (*translate.MODEL_IDS, "aurora-embed-m3")]}


@app.get("/v1/capabilities")
async def capabilities(request: Request):
    s = await registry.snapshot(); s["lane"] = lane.heavy.stats(); return s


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
    if visao_chat.tem_media(b.get("messages")):   # imagens/ficheiros: modelo de visão local em vez de 400
        if "vision" not in c["key"]["scopes"]: raise ApiError(403, "permission_denied", "Key lacks permission for images")
        async with lane.heavy.slot():
            result = await visao_chat.openai(b, c["rid"])
        p = {"model": result["model"]}; headers = {"X-Aurora-Trace": c["rid"], "X-Aurora-Components": "gateway,vision"}
    else:
        p = translate.chat_request({**b, "stream": False})
        r = await _core_chat(p, _principal(c))
        result = translate.chat_response(r.body, p["model"], c["rid"])
        headers = _headers(r, c["rid"])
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
    r = await _core_chat(p, _principal(c))
    return JSONResponse(translate.responses_response(r.body, p["model"], c["rid"], b), headers=_headers(r, c["rid"]))


@app.post("/v1/messages")
async def messages(request: Request):
    c = _ctx(request); b = await _json(request)
    if visao_chat.tem_media(b.get("messages")):   # imagens/documentos: modelo de visão local em vez de 400
        if "vision" not in c["key"]["scopes"]: raise ApiError(403, "permission_denied", "Key lacks permission for images")
        async with lane.heavy.slot():
            return JSONResponse(await visao_chat.anthropic(b, c["rid"]), headers={"X-Aurora-Trace": c["rid"], "X-Aurora-Components": "gateway,vision"})
    p = translate.messages_request(b)
    r = await _core_chat(p, _principal(c))
    return JSONResponse(translate.messages_response(r.body, p["model"], c["rid"]), headers=_headers(r, c["rid"]))


@app.post("/v1/embeddings")
async def embeddings(request: Request):
    c = _ctx(request); b = await _json(request)
    if b.get("model") not in (None, "aurora-embed-m3"): raise ApiError(404, "model_not_found", "Model not found: use aurora-embed-m3")
    if b.get("dimensions") is not None: raise translate.unsupported("dimensions (fixed 1024)")
    inp = b.get("input"); inp = [inp] if isinstance(inp, str) else inp
    if not isinstance(inp, list) or not 1 <= len(inp) <= 64 or not all(isinstance(x, str) and 1 <= len(x) <= 8000 for x in inp):
        raise ApiError(400, "invalid_request_error", "input must be a string or a list of 1..64 non-empty strings (max 8000 chars; token arrays unsupported)")
    fmt = b.get("encoding_format") or "float"
    if fmt not in ("float", "base64"): raise translate.unsupported("encoding_format " + str(fmt))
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
    async with lane.heavy.slot():
        r = await core_client.call("POST", "/v1/compute/concrete-volume", payload, _principal(c))
    if r.status != 200 or not isinstance(r.body, dict): raise ApiError(400, "invalid_request_error", "Invalid inputs for calculation")
    progress(0.95)
    return {"object": "aurora.calculation", "operation": "concrete_volume", "result": r.body, "engine": "aurora-core", "core_request_id": r.request_id, "deterministic": True}


@app.post("/v1/calculations")
async def calculations(request: Request): return await _calc(_ctx(request), await _json(request))


# ---------------------------------------------------------------- files / engines
def _load_files(c, body, allow_inline=True):
    out = []
    for f in (body.get("files") or []):
        if not isinstance(f, dict): raise ApiError(400, "invalid_request_error", "Invalid file reference")
        if f.get("file_id"):
            m, raw = filestore.read(c["owner"], f["file_id"]); out.append((m["filename"], raw))
        elif allow_inline and f.get("data_base64"):
            try: raw = base64.b64decode(f["data_base64"], validate=True)
            except (ValueError, TypeError): raise ApiError(400, "invalid_request_error", "Invalid base64")
            if not 0 < len(raw) <= config.MAX_FILE: raise ApiError(413, "request_too_large", "File too large")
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
        mk = lambda: orchestrator.Run(c["owner"], _principal(c), c["key"].get("max_steps", config.DEFAULT_MAX_STEPS), progress)
        r = await extras.maybe(c, body, mk, filestore)
        if r is not None: return r
    fl = _load_files(c, body)
    for n, raw in fl:
        k = orchestrator.kind_of(n, raw)
        if k == "unknown": raise ApiError(400, "invalid_request_error", "Unsupported file type: " + n)
        if KIND_SCOPE[k] not in c["key"]["scopes"]: raise ApiError(403, "permission_denied", "Key lacks permission for " + k + " files")
    req = {"input": body.get("input") or body.get("question") or "", "options": dict(body.get("options") or {})}
    if force: req["options"].setdefault("engines", force)
    allowed = c["key"].get("engines")
    if allowed:                                  # verify the exact chain that will run, then pin it
        asked = req["options"].get("engines")
        chain = asked if isinstance(asked, list) else orchestrator.plan(str(req["input"])[:config.MAX_CONTEXT_CHARS], [orchestrator.kind_of(n, b) for n, b in fl], req["options"])
        if any(str(st).split(":")[0] not in allowed for st in chain): raise ApiError(403, "engine_not_allowed", "Engine not authorised for this key")
        req["options"]["engines"] = list(chain)
    if not isinstance(req["input"], str): raise ApiError(400, "invalid_request_error", "input must be a string")
    if not req["input"].strip() and not fl: raise ApiError(400, "invalid_request_error", "input or files required")
    run = orchestrator.Run(c["owner"], _principal(c), min(int(req["options"].get("max_steps", c["key"].get("max_steps", config.DEFAULT_MAX_STEPS))), c["key"].get("max_steps", config.DEFAULT_MAX_STEPS)), progress)
    res = await orchestrator.execute(run, req, fl); progress(0.98); return res


@app.post("/v1/files")
async def upload(request: Request):
    c = _ctx(request); ct = c["ctype"]
    if ct.startswith("multipart/form-data"):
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


@app.post("/v1/aurora/run")
async def aurora_run(request: Request): return await _orchestrate(_ctx(request), await _json(request))


@app.post("/v1/aurora/memory")
async def memory(request: Request):
    c = _ctx(request); b = await _json(request)
    act = b.get("action")
    if act not in ("put", "list", "delete", "search", "recall"): raise ApiError(400, "invalid_request_error", "action must be put|list|delete|search|recall")
    async with lane.worker.slot():
        return await worker_client.run("memory", owner=c["owner"], action=act, name=b.get("name"), text=b.get("text"), query=b.get("query"), limit=b.get("limit", 3))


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
            r = await _core_chat(p, _principal(c)); pr(0.95); return translate.chat_response(r.body, p["model"], c["rid"])
    elif kind in ("orchestrate", "document", "image"):
        for n, raw in _load_files(c, inp):   # fail fast on permissions before queuing
            if KIND_SCOPE.get(orchestrator.kind_of(n, raw), "x") not in c["key"]["scopes"]: raise ApiError(403, "permission_denied", "Key lacks permission for this file type")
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
