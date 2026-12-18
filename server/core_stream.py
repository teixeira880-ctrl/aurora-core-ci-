"""Token streaming lane of the Core: POST /v1/core/chat/stream (OpenAI chat.completion.chunk SSE).

The existing /v1/chat/completions route is unchanged (it still answers 400 to stream=true). This route:
  - validates the request and takes the SAME capacity semaphore as run_inference, before any byte is sent, so
    unknown model / busy / upstream refusal stay plain HTTP errors (4xx/5xx JSON), never a 200 stream;
  - streams Ollama's /v1/chat/completions (stream=true, include_usage) chunk by chunk, re-labelled with the Aurora alias;
  - enforces a first-token deadline and an inter-token deadline; a deadline or upstream failure after the stream has
    started ends it with an in-band error frame (no [DONE]), so clients can tell an incomplete answer from a complete one;
  - releases capacity exactly once in every path (completion, error, client disconnect, task cancellation).
Runs inside the Guardian streaming lane (server/v888_guardian.py), which validates every frame.
"""
import asyncio, json, os, time

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse

PATH = "/v1/core/chat/stream"
MAX_BODY = 2 * 1024 * 1024


def _env(name, default):
    try: return max(1.0, float(os.environ.get(name, default)))
    except ValueError: return float(default)


FIRST_TOKEN_SECONDS = _env("AURORA_STREAM_FIRST_TOKEN_SECONDS", 120)   # covers a cold model load (47.7 s measured on CPU)
INTER_TOKEN_SECONDS = _env("AURORA_STREAM_INTER_TOKEN_SECONDS", 30)


def _frame(obj):
    return "data: " + json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n\n"


def _error_frame(code, message):
    return _frame({"error": {"code": code, "message": message}})


class _Released:
    """Idempotent capacity release + upstream close, callable from any path."""
    def __init__(self, capacity, stats, client, start):
        self.capacity, self.stats, self.client, self.start, self.done = capacity, stats, client, start, False
        self.resp = None

    async def __call__(self):
        if self.done: return
        self.done = True
        try:
            if self.resp is not None: await self.resp.aclose()
        except Exception: pass
        try: await self.client.aclose()
        except Exception: pass
        self.stats["total_seconds"] += round(time.monotonic() - self.start, 3)
        self.capacity.release()


class _GuardedStream(StreamingResponse):
    """StreamingResponse whose cleanup runs even if the body iterator never starts (early cancel / disconnect)."""
    def __init__(self, content, cleanup, **kw):
        super().__init__(content, **kw); self._cleanup = cleanup

    async def __call__(self, scope, receive, send):
        try: await super().__call__(scope, receive, send)
        finally: await self._cleanup()


def routes(authenticate, models, capacity, stats, ollama_url):
    r = APIRouter()

    @r.post(PATH)
    async def chat_stream(request: Request):
        authenticate(request)
        raw = bytearray()
        async for chunk in request.stream():
            raw.extend(chunk)
            if len(raw) > MAX_BODY: raise HTTPException(413, "Request too large")
        try: payload = json.loads(raw)
        except ValueError: raise HTTPException(400, "Invalid JSON")
        if not isinstance(payload, dict): raise HTTPException(400, "Invalid request")
        model = payload.get("model", "aurora-fast")
        if not isinstance(model, str) or model not in models: raise HTTPException(400, "Unknown model")
        if not isinstance(payload.get("messages"), list): raise HTTPException(400, "Messages required")
        upstream = {k: v for k, v in payload.items() if k in ("messages", "temperature", "top_p", "max_tokens", "stop", "seed")}
        upstream.update(model=models[model], stream=True, stream_options={"include_usage": True})

        try: await asyncio.wait_for(capacity.acquire(), timeout=5)
        except asyncio.TimeoutError: raise HTTPException(503, "Please retry later", headers={"Retry-After": "5"})
        start = time.monotonic(); stats["requests"] += 1
        client = httpx.AsyncClient(timeout=httpx.Timeout(connect=5, read=FIRST_TOKEN_SECONDS, write=30, pool=5), trust_env=False)
        release = _Released(capacity, stats, client, start)
        try:
            resp = await client.send(client.build_request("POST", ollama_url + "/v1/chat/completions", json=upstream), stream=True)
            release.resp = resp
            if resp.is_error:
                stats["errors"] += 1; await release(); raise HTTPException(502, "Local inference failed")
        except HTTPException: raise
        except httpx.TimeoutException:
            stats["errors"] += 1; await release(); raise HTTPException(504, "Inference timeout")
        except httpx.HTTPError:
            stats["errors"] += 1; await release(); raise HTTPException(503, "Please retry later", headers={"Retry-After": "5"})
        except BaseException:
            await release(); raise

        async def body():
            lines = resp.aiter_lines(); first = True; ok = False
            try:
                while True:
                    try: line = await asyncio.wait_for(lines.__anext__(), FIRST_TOKEN_SECONDS if first else INTER_TOKEN_SECONDS)
                    except StopAsyncIteration: break
                    if not line.startswith("data:"): continue
                    data = line[5:].strip()
                    if data == "[DONE]": ok = True; break
                    obj = json.loads(data)
                    if not isinstance(obj, dict) or not isinstance(obj.get("choices"), list): raise ValueError("invalid upstream chunk")
                    obj["model"] = model; first = False
                    yield _frame(obj)
                if ok:
                    stats["success"] += 1; yield "data: [DONE]\n\n"
                else:
                    stats["errors"] += 1; yield _error_frame("UPSTREAM_INCOMPLETE", "The model stream ended without completion")
            except asyncio.TimeoutError:
                stats["errors"] += 1
                yield _error_frame("FIRST_TOKEN_TIMEOUT" if first else "INTER_TOKEN_TIMEOUT", "Inference timeout")
            except (httpx.HTTPError, ValueError):
                stats["errors"] += 1; yield _error_frame("UPSTREAM_FAILED", "Local inference failed")
            finally:
                await release()

        try:
            return _GuardedStream(body(), release, media_type="text/event-stream",
                                  headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no", "X-Aurora-Streaming": "tokens"})
        except BaseException:
            await release(); raise

    return r
