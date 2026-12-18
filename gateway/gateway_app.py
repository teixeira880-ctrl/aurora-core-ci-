"""Aurora test gateway for ConstruPilot: OpenAI-compatible, auth'd, rate-limited, isolated.
Talks ONLY to the local Ollama engine with a fixed model allowlist. Never imports Aurora code."""
import asyncio, json, logging, os, time, uuid
from collections import deque
from pathlib import Path
from urllib.parse import urlparse

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

import keystore

def _env(name, default, cast=int):
    return cast(os.environ.get("AURORA_GW_" + name, default))

UPSTREAM = os.environ.get("AURORA_GW_UPSTREAM", "http://127.0.0.1:11434")
if urlparse(UPSTREAM).hostname not in ("127.0.0.1", "localhost"):
    raise SystemExit("upstream must be local")

# public alias -> real local engine tag (same mapping as Aurora main.py)
MODELS = {"aurora-fast": "granite3.3:2b", "aurora-pro": "qwen3:4b-instruct-2507-q4_K_M"}

MAX_BODY = _env("MAX_BODY", 128 * 1024)
MAX_MESSAGES = 40
MAX_MSG_CHARS = 16000
MAX_TOTAL_CHARS = 48000
MAX_TOKENS_CAP = _env("MAX_TOKENS_CAP", 1024)
DEFAULT_MAX_TOKENS = 512
RATE_CHAT = _env("RATE_CHAT", 10)        # chat requests per key per minute
RATE_LIGHT = _env("RATE_LIGHT", 60)      # /health and /v1/models per key per minute
FAIL_LIMIT = 30                          # invalid-auth attempts per minute before 429
MAX_QUEUE = _env("MAX_QUEUE", 2)         # waiting requests besides the one generating
QUEUE_WAIT = _env("QUEUE_WAIT", 20)      # s; queue wait + generation stays under ~100 s (Cloudflare)
GEN_TIMEOUT = _env("GEN_TIMEOUT", 75)
BODY_DEADLINE = 10

SYSTEM_PROMPT = ("You are Aurora, a local text assistant. You have no tools, files, memory, internet "
                 "or ability to execute actions; never claim otherwise. Reply in the user's language; "
                 "for Portuguese use European Portuguese. Do not invent measurements or certify "
                 "engineering calculations; ask for missing inputs.")

BLOCKED_FIELDS = {"tools", "tool_choice", "functions", "function_call", "parallel_tool_calls", "logprobs",
                  "top_logprobs", "logit_bias", "audio", "modalities", "prediction", "web_search_options"}

LOGDIR = Path(os.environ.get("AURORA_GW_LOGS") or Path(__file__).resolve().parent / "logs")
LOGDIR.mkdir(parents=True, exist_ok=True)
log = logging.getLogger("aurora.gateway")
log.setLevel(logging.INFO)
if not log.handlers:
    h = logging.FileHandler(LOGDIR / "gateway.log", encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(message)s"))
    log.addHandler(h)

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
SEM = asyncio.Semaphore(1)
waiting = 0
hits: dict[str, deque] = {}
fails: deque = deque()


def err(status, code, message, headers=None):
    return JSONResponse({"error": {"message": message, "type": "invalid_request_error" if status < 500 and status != 429 else "server_error", "code": code}},
                        status_code=status, headers=headers or {})


def limited(bucket: str, limit: int) -> bool:
    now = time.monotonic()
    q = hits.setdefault(bucket, deque())
    while q and now - q[0] > 60:
        q.popleft()
    if len(q) >= limit:
        return True
    q.append(now)
    return False


class Guard:
    """Pure ASGI: authentication and rate limiting run BEFORE routing, for every path."""
    def __init__(self, app): self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        t0 = time.monotonic()
        rid = uuid.uuid4().hex[:16]
        path = scope.get("path", "")
        method = scope.get("method", "")
        state = {"status": 0, "kid": "-"}

        async def tx(msg):
            if msg["type"] == "http.response.start":
                state["status"] = msg["status"]
                msg = {**msg, "headers": list(msg.get("headers", [])) + [(b"x-request-id", rid.encode())]}
            await send(msg)

        async def reject(resp):
            await resp(scope, receive, tx)

        try:
            auth = dict(scope["headers"]).get(b"authorization", b"").decode("latin-1")
            token = auth[7:] if auth[:7].lower() == "bearer " else ""
            kid = keystore.verify(token.strip())
            if not kid:
                now = time.monotonic()
                while fails and now - fails[0] > 60:
                    fails.popleft()
                fails.append(now)
                if len(fails) > FAIL_LIMIT:
                    return await reject(err(429, "rate_limited", "Too many requests", {"Retry-After": "60"}))
                return await reject(err(401, "invalid_api_key", "Invalid API key",
                                        {"WWW-Authenticate": "Bearer"}))
            state["kid"] = kid
            heavy = method == "POST" and path == "/v1/chat/completions"
            if limited(kid + (":chat" if heavy else ":light"), RATE_CHAT if heavy else RATE_LIGHT):
                return await reject(err(429, "rate_limit_exceeded", "Rate limit exceeded", {"Retry-After": "60"}))
            await self.app(scope, receive, tx)
        finally:
            # metadata only: no headers, no bodies, no query string
            log.info("%s %s %s %s %s %dms", rid, state["kid"], method, path[:64], state["status"],
                     (time.monotonic() - t0) * 1000)


@app.exception_handler(404)
async def not_found(request, exc):
    return err(404, "not_found", "Not found")


@app.exception_handler(405)
async def not_allowed(request, exc):
    return err(405, "method_not_allowed", "Method not allowed")


@app.get("/health")
async def health():
    return {"status": "ok", "service": "aurora-test-gateway", "models": list(MODELS)}


@app.get("/v1/models")
async def models():
    return {"object": "list", "data": [{"id": m, "object": "model", "created": 0, "owned_by": "aurora"} for m in MODELS]}


def _clean_messages(msgs):
    if not isinstance(msgs, list) or not msgs or len(msgs) > MAX_MESSAGES:
        return None, "messages must be a non-empty list (max %d)" % MAX_MESSAGES
    out, total = [], 0
    for m in msgs:
        if not isinstance(m, dict) or m.get("role") not in ("system", "user", "assistant"):
            return None, "unsupported message role"
        if set(m) - {"role", "content", "name"}:
            return None, "unsupported message field"
        c = m.get("content")
        if isinstance(c, list):
            parts = []
            for p in c:
                if not isinstance(p, dict) or p.get("type") != "text" or not isinstance(p.get("text"), str):
                    return None, "only text content is supported"
                parts.append(p["text"])
            c = "\n".join(parts)
        if not isinstance(c, str) or not c.strip():
            return None, "content must be non-empty text"
        if len(c) > MAX_MSG_CHARS:
            return None, "message too long"
        total += len(c)
        out.append({"role": m["role"], "content": c})
    if total > MAX_TOTAL_CHARS:
        return None, "conversation too long"
    return out, None


async def _read_body(request: Request):
    cl = request.headers.get("content-length")
    if cl is not None and (not cl.isdigit() or int(cl) > MAX_BODY):
        return None, err(413, "request_too_large", "Request too large")
    buf, deadline = bytearray(), time.monotonic() + BODY_DEADLINE
    it = request.stream().__aiter__()
    while True:
        left = deadline - time.monotonic()
        if left <= 0:
            return None, err(408, "request_timeout", "Request timeout")
        try:
            chunk = await asyncio.wait_for(it.__anext__(), left)
        except StopAsyncIteration:
            break
        except asyncio.TimeoutError:
            return None, err(408, "request_timeout", "Request timeout")
        buf.extend(chunk)
        if len(buf) > MAX_BODY:
            return None, err(413, "request_too_large", "Request too large")
    return bytes(buf), None


@app.post("/v1/chat/completions")
async def chat(request: Request):
    global waiting
    raw, bad = await _read_body(request)
    if bad:
        return bad
    try:
        body = json.loads(raw)
    except ValueError:
        return err(400, "invalid_json", "Invalid JSON")
    if not isinstance(body, dict):
        return err(400, "invalid_request", "Body must be an object")
    blocked = BLOCKED_FIELDS & set(body)
    if blocked:
        return err(400, "unsupported_parameter", "Unsupported parameter: " + ", ".join(sorted(blocked)))
    if body.get("stream"):
        return err(400, "stream_not_supported", "Streaming is not supported")
    if body.get("n", 1) != 1:
        return err(400, "unsupported_parameter", "Only n=1 is supported")
    model = body.get("model", "aurora-fast")
    if not isinstance(model, str) or model not in MODELS:
        return err(404, "model_not_found", "Unknown model")
    msgs, why = _clean_messages(body.get("messages"))
    if why:
        return err(400, "invalid_messages", why)

    up = {"model": MODELS[model], "stream": False,
          "messages": [{"role": "system", "content": SYSTEM_PROMPT}] + msgs}
    mt = body.get("max_completion_tokens", body.get("max_tokens", DEFAULT_MAX_TOKENS))
    if not isinstance(mt, int) or isinstance(mt, bool) or mt < 1:
        return err(400, "invalid_parameter", "max_tokens must be a positive integer")
    up["max_tokens"] = min(mt, MAX_TOKENS_CAP)
    for k, lo, hi in (("temperature", 0, 2), ("top_p", 0, 1)):
        if k in body and body[k] is not None:
            v = body[k]
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not lo <= v <= hi:
                return err(400, "invalid_parameter", f"invalid {k}")
            up[k] = v
    if body.get("seed") is not None:
        if isinstance(body["seed"], bool) or not isinstance(body["seed"], int):
            return err(400, "invalid_parameter", "invalid seed")
        up["seed"] = body["seed"]
    st = body.get("stop")
    if st is not None:
        st = [st] if isinstance(st, str) else st
        if not isinstance(st, list) or len(st) > 4 or not all(isinstance(s, str) and 0 < len(s) <= 64 for s in st):
            return err(400, "invalid_parameter", "invalid stop")
        up["stop"] = st

    if SEM.locked() and waiting >= MAX_QUEUE:
        return err(503, "server_busy", "Server busy, retry later", {"Retry-After": "10"})
    waiting += 1
    try:
        await asyncio.wait_for(SEM.acquire(), QUEUE_WAIT)
    except asyncio.TimeoutError:
        return err(503, "server_busy", "Server busy, retry later", {"Retry-After": "10"})
    finally:
        waiting -= 1
    try:
        async with httpx.AsyncClient(trust_env=False, timeout=httpx.Timeout(GEN_TIMEOUT, connect=3)) as c:
            r = await asyncio.wait_for(c.post(UPSTREAM + "/v1/chat/completions", json=up), GEN_TIMEOUT)
        if r.is_error:
            return err(502, "upstream_error", "Local inference failed")
        d = r.json()
        ch = d["choices"][0]
        content = ch["message"]["content"]
        if not isinstance(content, str):
            raise ValueError("bad content")
        u = d.get("usage") or {}
        return {"id": "chatcmpl-" + uuid.uuid4().hex[:24], "object": "chat.completion",
                "created": int(time.time()), "model": model,
                "choices": [{"index": 0, "message": {"role": "assistant", "content": content},
                             "finish_reason": ch.get("finish_reason") or "stop"}],
                "usage": {k: int(u.get(k, 0) or 0) for k in ("prompt_tokens", "completion_tokens", "total_tokens")}}
    except (asyncio.TimeoutError, httpx.TimeoutException):
        return err(504, "timeout", "Inference timeout")
    except httpx.HTTPError:
        return err(503, "upstream_unavailable", "Local model unavailable", {"Retry-After": "10"})
    except (ValueError, KeyError, IndexError, TypeError):
        return err(502, "bad_upstream_response", "Invalid model response")
    finally:
        SEM.release()


app.add_middleware(Guard)
