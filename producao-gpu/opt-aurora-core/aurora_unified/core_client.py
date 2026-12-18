"""The ONLY path from the gateway to the Aurora core. Fixed (method, path) allowlist; key kept in memory.
The core owns the shared fair queue; we identify ourselves per API key with X-Aurora-Principal."""
import asyncio, time
import httpx
import config
from errors import ApiError, overloaded

ALLOW = {("GET", "/health"), ("GET", "/v1/guardian/status"), ("POST", "/v1/chat/completions"), ("POST", "/v1/embeddings"),
         ("POST", "/v1/compute/concrete-volume"), ("GET", "/v1/universal/status"), ("POST", "/v1/scheduler/lease")}
_client = None


def client():
    global _client
    if _client is None:
        _client = httpx.AsyncClient(base_url=config.CORE_URL, trust_env=False, follow_redirects=False,
                                    timeout=httpx.Timeout(config.GEN_TIMEOUT + 5, connect=3))
    return _client


class CoreResult:
    def __init__(self, status, body, headers):
        self.status, self.body = status, body
        self.request_id = headers.get("x-aurora-request-id", "")
        self.guardian = headers.get("x-aurora-guardian", "")


def _hdr(principal): return {"Authorization": "Bearer " + config.CORE_KEY, "X-Aurora-Principal": principal}


async def call(method, path, payload=None, principal="gw", timeout=None):
    """One call through the core Guardian. The core queues fairly; GUARDIAN_BUSY now means queue full / wait expired -> 503 to the client.
    Closing this call (timeout/cancel) makes the core cancel the request and free its slot."""
    if (method, path) not in ALLOW:
        raise RuntimeError("core path not allowed")
    try:
        r = await asyncio.wait_for(client().request(method, path, json=payload, headers=_hdr(principal)), timeout or config.GEN_TIMEOUT + config.QUEUE_WAIT)
    except (asyncio.TimeoutError, httpx.TimeoutException):
        raise ApiError(504, "timeout", "Inference timeout")
    except httpx.HTTPError:
        raise ApiError(503, "server_overloaded", "Aurora core unavailable", {"Retry-After": "10"})
    try: body = r.json()
    except ValueError: body = None
    if r.status_code == 503 and isinstance(body, dict) and (body.get("error") or {}).get("code") == "GUARDIAN_BUSY":
        raise overloaded(int(r.headers.get("retry-after", "10")))
    if r.status_code in (401, 403):
        raise ApiError(503, "server_overloaded", "Aurora core unavailable", {"Retry-After": "30"})   # our credentials problem, never a client 401
    return CoreResult(r.status_code, body, r.headers)


class Lease:
    """Holds the core's single inference slot for engines that call the model outside the core (e.g. rc_vision -> Ollama)."""
    def __init__(self, principal, seconds=120): self.principal, self.seconds, self.id = principal, seconds, None
    async def __aenter__(self):
        r = await call("POST", "/v1/scheduler/lease", {"max_seconds": self.seconds}, self.principal, timeout=config.QUEUE_WAIT + 10)
        if r.status == 404: self.id = None; return self            # older core without leases: degrade to gateway-side serialisation only
        if r.status != 200 or not isinstance(r.body, dict): raise overloaded()
        self.id = r.body["lease_id"]; return self
    async def __aexit__(self, *a):
        if self.id:
            try: await client().delete("/v1/scheduler/lease/" + self.id, headers=_hdr(self.principal), timeout=5)
            except httpx.HTTPError: pass


async def guardian_status():
    try:
        r = await client().get("/v1/guardian/status", headers=_hdr("gateway-probe"), timeout=3)
        return r.json() if r.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        return None


async def core_health():
    try:
        r = await client().get("/health", timeout=3)
        return r.json() if r.status_code == 200 else None
    except (httpx.HTTPError, ValueError):
        return None
