"""Authenticated loopback client to the RC5.9 worker (separate Python environment)."""
import asyncio, base64
import httpx
import config
from errors import ApiError, overloaded

_c = None
def _client():
    global _c
    if _c is None: _c = httpx.AsyncClient(base_url=config.WORKER_URL, trust_env=False, timeout=httpx.Timeout(config.WORKER_TIMEOUT + 10, connect=3))
    return _c


async def run(op, **params):
    """Returns result dict. Raises ApiError with honest codes: 503 when the worker is down/busy, 422->400 when the engine rejects input."""
    for attempt in range(6):
        try:
            r = await _client().post("/run", json={"op": op, "params": params}, headers={"X-Worker-Token": config.WORKER_TOKEN})
        except httpx.TimeoutException: raise ApiError(504, "timeout", "Engine timeout")
        except httpx.HTTPError: raise ApiError(503, "server_overloaded", "Engine worker unavailable", {"Retry-After": "15"})
        if r.status_code == 503 and r.json().get("busy"):
            await asyncio.sleep(0.5 * (attempt + 1)); continue
        break
    else:
        raise overloaded()
    try: b = r.json()
    except ValueError: raise ApiError(502, "bad_gateway", "Invalid worker response")
    if r.status_code == 200: return b["result"]
    if r.status_code == 422: raise ApiError(400, "invalid_request_error", "Engine rejected the input: " + b.get("detail", ""))
    if r.status_code == 504: raise ApiError(504, "timeout", "Engine timeout")
    if r.status_code == 401: raise ApiError(503, "server_overloaded", "Engine worker unavailable", {"Retry-After": "30"})
    raise ApiError(502, "engine_failure", "Engine failure: " + str(b.get("detail", ""))[:200])


async def status():
    try:
        r = await _client().post("/run", json={"op": "status"}, headers={"X-Worker-Token": config.WORKER_TOKEN}, timeout=4)
        return r.json()["result"] if r.status_code == 200 else None
    except (httpx.HTTPError, ValueError, KeyError):
        return None


def enc(raw): return base64.b64encode(raw).decode("ascii")
