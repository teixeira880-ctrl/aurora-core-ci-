import os
import secrets
import asyncio
import time
import json
import httpx
import psutil

from pathlib import Path
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles

BASE_DIR = Path(__file__).resolve().parent.parent
START_TIME = time.monotonic()
STARTED_AT = time.strftime("%Y-%m-%dT%H:%M:%S%z")


def _official_version():
    """Single source of truth: C:\\AuroraAPI\\VERSION (official launcher). Never hand-written here."""
    try:
        v = (BASE_DIR / "VERSION").read_text(encoding="utf-8").strip()
        return v if v and len(v) <= 40 and all(c.isalnum() or c in ".-+" for c in v) else "unknown"
    except OSError:
        return "unknown"


APP_VERSION = _official_version()

app = FastAPI(
    title="Aurora Universal Intelligence",
    description="Independent AI Infrastructure",
    version=APP_VERSION
)

app.mount(
    "/assets",
    StaticFiles(directory=BASE_DIR / "dashboard" / "assets"),
    name="assets"
)

API_KEY = os.environ["AURORA_API_KEY"]
# CORE_OLLAMA_URL aponta para outro Ollama (ex.: GPU alugada através de túnel SSH em 127.0.0.1:11435); por omissão o local.
OLLAMA = os.environ.get("CORE_OLLAMA_URL") or "http://127.0.0.1:11434"

MODELS = {
    # CORE_FAST_MODEL: modelo rápido do híbrido (ex.: aurora-4b) para os passos internos (JSON de intenção/parâmetros);
    # sem a variável fica o granite.
    "aurora-fast": os.environ.get("CORE_FAST_MODEL") or "granite3.3:2b",
    # CORE_PRO_MODEL troca o modelo por trás de «aurora-pro» só para ensaios (ex.: qwen3:30b-a3b-instruct-2507-q4_K_M);
    # sem a variável fica o modelo validado.
    "aurora-pro": os.environ.get("CORE_PRO_MODEL") or "qwen3:4b-instruct-2507-q4_K_M",
    # CORE_THINK_MODEL: modelo de raciocínio do híbrido (ex.: deepseek-r1:32b); sem a variável usa o aurora-pro
    "aurora-raciocinio": os.environ.get("CORE_THINK_MODEL") or os.environ.get("CORE_PRO_MODEL") or "qwen3:4b-instruct-2507-q4_K_M",
    # CORE_LONG_MODEL: modelo de contexto longo (ex.: aurora-longa, Qwen2.5-14B-Instruct-1M com num_ctx 131072);
    # sem a variável usa o aurora-pro
    "aurora-longa": os.environ.get("CORE_LONG_MODEL") or os.environ.get("CORE_PRO_MODEL") or "qwen3:4b-instruct-2507-q4_K_M",
    # aurora-vision (Genesis phase II, S11): the vision model, reached only through the Core and its Guardian like every
    # other model. Images arrive as OpenAI image_url data: parts; the gateway keeps the whole body under the Guardian's 2 MB.
    "aurora-vision": os.environ.get("CORE_VISION_MODEL") or "qwen2.5vl:7b"
}

capacity = asyncio.Semaphore(int(os.environ.get("CORE_CAPACIDADE", "1")))   # 17/12: >1 com o qwen4 no vLLM

stats = {
    "requests": 0,
    "success": 0,
    "errors": 0,
    "total_seconds": 0
}


def authenticate(request):
    received = request.headers.get("authorization", "")
    expected = "Bearer " + API_KEY

    if not secrets.compare_digest(
        received.encode("utf-8"),
        expected.encode("utf-8")
    ):
        raise HTTPException(401, "Invalid API key")


@app.get("/", include_in_schema=False)
async def dashboard():
    return FileResponse(
        BASE_DIR / "dashboard" / "index.html",
        media_type="text/html; charset=utf-8",
        headers={"Cache-Control": "no-store", "X-Frame-Options": "DENY",
                 "Content-Security-Policy": "frame-ancestors 'none'", "Referrer-Policy": "no-referrer"}
    )


@app.get("/live")
async def live():
    """Liveness only: the process answers HTTP. Does not touch Ollama (that is /health), so it stays fast even when a dependency is slow."""
    return {"ok": True, "service": "aurora-core"}


_health_lock = asyncio.Lock()
_health_client = None
_health_result = None
_health_until = 0.0


@app.on_event("shutdown")
async def _close_health_client():
    global _health_client, _health_result, _health_until
    if _health_client is not None:
        await _health_client.aclose()
    _health_client = _health_result = None
    _health_until = 0.0


@app.get("/health")
async def health():
    global _health_client, _health_result, _health_until
    # Keep the real Ollama readiness check, but share it across concurrent polls.
    async with _health_lock:
        if time.monotonic() >= _health_until:
            if _health_client is None:
                _health_client = httpx.AsyncClient(timeout=5, trust_env=False)
            try:
                response = await _health_client.get(OLLAMA + "/api/tags")
                response.raise_for_status()
                _health_result = True
            except httpx.HTTPError:
                _health_result = False
            _health_until = time.monotonic() + (3 if _health_result else 1)
        if not _health_result:
            raise HTTPException(503, "Model server unavailable")

    return {
        "service": "Aurora API",
        "version": APP_VERSION,
        "started_at": STARTED_AT,
        "status": "online",
        "mode": "LOCAL_ONLY",
        "uptime_seconds": round(
            time.monotonic() - START_TIME
        )
    }


@app.get("/v1/system")
async def system(request: Request):
    authenticate(request)

    memory = psutil.virtual_memory()
    disk = psutil.disk_usage(str(BASE_DIR))

    return {
        "cpu_percent": psutil.cpu_percent(interval=None),
        "cpu_cores": psutil.cpu_count(),
        "ram_total_gb": round(memory.total / 1024**3, 2),
        "ram_used_gb": round(memory.used / 1024**3, 2),
        "ram_percent": memory.percent,
        "disk_total_gb": round(disk.total / 1024**3, 2),
        "disk_free_gb": round(disk.free / 1024**3, 2),
        "uptime_seconds": round(
            time.monotonic() - START_TIME
        ),
        "mode": "LOCAL_ONLY"
    }


@app.get("/v1/engines")
async def engines(request: Request):
    authenticate(request)

    try:
        async with httpx.AsyncClient(
            timeout=10,
            trust_env=False
        ) as client:
            response = await client.get(
                OLLAMA + "/api/tags"
            )
            response.raise_for_status()

        data = response.json()

        return {
            "engines": [
                {
                    "name": model.get("name"),
                    "size_gb": round(
                        model.get("size", 0) / 1024**3, 2
                    ),
                    "details": model.get("details", {})
                }
                for model in data.get("models", [])
            ]
        }

    except (httpx.HTTPError, ValueError):
        raise HTTPException(
            503,
            "Model server unavailable"
        )


@app.get("/v1/models")
async def models(request: Request):
    authenticate(request)

    return {
        "object": "list",
        "data": [
            {
                "id": name,
                "object": "model",
                "owned_by": "aurora"
            }
            for name in MODELS
        ]
    }


@app.get("/v1/stats")
async def statistics(request: Request):
    authenticate(request)

    return {
        **stats,
        "average_seconds": round(
            stats["total_seconds"] / stats["requests"], 3
        ) if stats["requests"] else 0
    }


async def run_inference(payload, model):
    """Single in-process inference path (alias mapping, capacity, Ollama). Used by the HTTP route and by in-process callers
    such as /v1/core/ask, which already run inside a Guardian slot and must not re-enter the Guardian over HTTP."""
    payload = dict(payload)
    if os.environ.get("CORE_SOFT_SWITCH") == "1" and model in ("aurora-pro", "aurora-raciocinio"):
        # Aurora Pro (Qwen3 de dois modos): o mesmo modelo responde depressa (/no_think) ou raciocina (/think)
        msgs = [dict(m) for m in payload.get("messages") or []]
        for m in reversed(msgs):
            if m.get("role") == "user" and isinstance(m.get("content"), str):
                m["content"] = m["content"].rstrip() + (" /think" if model == "aurora-raciocinio" else " /no_think"); break
        payload["messages"] = msgs
    payload["model"] = MODELS[model]
    payload["stream"] = False

    try:
        await asyncio.wait_for(
            capacity.acquire(),
            timeout=5
        )
    except asyncio.TimeoutError:
        raise HTTPException(
            503,
            "Please retry later",
            headers={"Retry-After": "5"}
        )

    start = time.monotonic()
    stats["requests"] += 1

    try:
        async with httpx.AsyncClient(
            timeout=900 if model == "aurora-longa" else 180,   # documentos longos: o prefill de 100k+ tokens demora minutos
            trust_env=False
        ) as client:
            response = await client.post(
                OLLAMA + "/v1/chat/completions",
                json=payload
            )

        if response.is_error:
            stats["errors"] += 1
            raise HTTPException(
                502,
                "Local inference failed"
            )

        result = response.json()

        if not isinstance(result, dict):
            raise ValueError("Invalid upstream response")

        # SEM_VAZIO: se o modelo gastou todos os tokens a raciocinar e a resposta veio vazia, repete sem raciocínio
        try: _c = (((result.get("choices") or [{}])[0].get("message") or {}).get("content"))
        except Exception: _c = "x"
        if model == "aurora-pro" and not str(_c or "").strip():
            _p2 = dict(payload)
            _p2["reasoning_effort"] = "none"
            try:
                async with httpx.AsyncClient(timeout=180, trust_env=False) as _cl:
                    _r2 = await _cl.post(OLLAMA + "/v1/chat/completions", json=_p2)
                if not _r2.is_error and isinstance(_r2.json(), dict): result = _r2.json()
            except httpx.HTTPError: pass
        result["model"] = model
        stats["success"] += 1

        return result

    except httpx.TimeoutException:
        stats["errors"] += 1
        raise HTTPException(504, "Inference timeout")

    except httpx.HTTPError:
        stats["errors"] += 1
        raise HTTPException(
            503,
            "Please retry later",
            headers={"Retry-After": "5"}
        )

    except ValueError:
        stats["errors"] += 1
        raise HTTPException(
            502,
            "Invalid model response"
        )

    finally:
        stats["total_seconds"] += round(
            time.monotonic() - start, 3
        )
        capacity.release()


@app.post("/v1/chat/completions")
async def chat(request: Request):
    authenticate(request)

    raw = bytearray()

    async for chunk in request.stream():
        raw.extend(chunk)

        if len(raw) > 2 * 1024 * 1024:
            raise HTTPException(413, "Request too large")

    try:
        payload = json.loads(raw)
    except ValueError:
        raise HTTPException(400, "Invalid JSON")

    if not isinstance(payload, dict):
        raise HTTPException(400, "Invalid request")

    model = payload.get("model", "aurora-fast")

    if not isinstance(model, str) or model not in MODELS:
        raise HTTPException(400, "Unknown model")

    if not isinstance(payload.get("messages"), list):
        raise HTTPException(400, "Messages required")

    if payload.get("stream"):
        raise HTTPException(
            400,
            "Streaming not available yet"
        )

    result = await run_inference(payload, model)
    return JSONResponse(
        content=result,
        media_type="application/json; charset=utf-8"
    )

async def run_embedding(inputs):
    """Embeddings with the local bge-m3 model (1024 dims), through the same capacity guard as chat."""
    try:
        await asyncio.wait_for(capacity.acquire(), timeout=5)
    except asyncio.TimeoutError:
        raise HTTPException(503, "Please retry later", headers={"Retry-After": "5"})
    try:
        async with httpx.AsyncClient(timeout=120, trust_env=False) as client:
            response = await client.post(OLLAMA + "/api/embed", json={"model": "bge-m3", "input": inputs})
        if response.is_error:
            raise HTTPException(502, "Local embedding failed")
        body = response.json()
        vectors = body.get("embeddings")
        if not isinstance(vectors, list) or len(vectors) != len(inputs) or not all(isinstance(v, list) and len(v) == 1024 for v in vectors):
            raise ValueError("Invalid embedding response")
        return {"object": "list", "model": "aurora-embed-m3",
                "data": [{"object": "embedding", "index": i, "embedding": v} for i, v in enumerate(vectors)],
                "usage": {"prompt_tokens": int(body.get("prompt_eval_count") or 0), "total_tokens": int(body.get("prompt_eval_count") or 0)}}
    except httpx.TimeoutException:
        raise HTTPException(504, "Embedding timeout")
    except httpx.HTTPError:
        raise HTTPException(503, "Please retry later", headers={"Retry-After": "5"})
    except ValueError:
        raise HTTPException(502, "Invalid embedding response")
    finally:
        capacity.release()


@app.post("/v1/embeddings")
async def embeddings(request: Request):
    authenticate(request)
    try:
        payload = json.loads(await request.body())
    except ValueError:
        raise HTTPException(400, "Invalid JSON")
    inputs = payload.get("input") if isinstance(payload, dict) else None
    if isinstance(inputs, str):
        inputs = [inputs]
    if not isinstance(inputs, list) or not 1 <= len(inputs) <= 64 or not all(isinstance(x, str) and 1 <= len(x) <= 8000 for x in inputs):
        raise HTTPException(400, "input must be 1..64 strings of 1..8000 characters")
    return JSONResponse(content=await run_embedding(inputs))


# AURORA_LEARNING_MODULE

@app.get("/v1/learning/packages")
async def learning_packages(request: Request):
    authenticate(request)

    path = BASE_DIR / "knowledge" / "registry" / "packages.json"

    if not path.is_file():
        raise HTTPException(404, "Registry not found")

    return json.loads(path.read_text(encoding="utf-8-sig"))


@app.get("/v1/learning/validation")
async def learning_validation(request: Request):
    authenticate(request)

    path = BASE_DIR / "knowledge" / "registry" / "deep_validation.json"

    if not path.is_file():
        raise HTTPException(404, "Validation not found")

    return json.loads(path.read_text(encoding="utf-8-sig"))


@app.get("/v1/learning/overview")
async def learning_overview(request: Request):
    authenticate(request)

    folder = BASE_DIR / "knowledge" / "registry"

    registry = json.loads(
        (folder / "packages.json").read_text(encoding="utf-8-sig")
    )

    validation = json.loads(
        (folder / "deep_validation.json").read_text(encoding="utf-8-sig")
    )

    reports = validation["packages"]

    return {
        "packages": registry["total_packages"],
        "files": registry["total_files"],
        "integrity_passed": registry["integrity_passed"],
        "validated_packages": len(reports),
        "jsonl_records": sum(
            p["statistics"].get("jsonl_records", 0)
            for p in reports
        ),
        "json_errors": sum(
            len(p["json_errors"]) for p in reports
        ),
        "secret_candidates": sum(
            len(p["secret_candidates"]) for p in reports
        ),
        "unscanned_files": sum(
            len(p["unscanned_files"]) for p in reports
        ),
        "training_approved": registry["approved_for_training"],
        "rag_approved": registry["approved_for_rag"],
        "training_active": False,
        "mode": "QUARANTINE"
    }



# AURORA_CORE_LAB_V5
from server.core_lab import routes as core_lab_routes
app.include_router(core_lab_routes(authenticate))


# AURORA_LAB_V6
from server.lab_v6 import routes as lab_v6_routes
app.include_router(lab_v6_routes(authenticate))

# AURORA_V8_REVIEW_LAB
from server.v8_lab import routes as v8_routes
app.include_router(v8_routes(authenticate))

# AURORA_V81_KNOWLEDGE
from server.v81_knowledge import routes as v81_routes
app.include_router(v81_routes(authenticate))

# AURORA_V82_RESEARCH
from server.v82_research import routes as v82_routes
app.include_router(v82_routes(authenticate))

# AURORA_V83_WEB
from server.v83_web import routes as v83_routes
app.include_router(v83_routes(authenticate))

# AURORA_V84_READER
from server.v84_reader import routes as v84_routes
app.include_router(v84_routes(authenticate))

# AURORA_V85_EVIDENCE
from server.v85_evidence import routes as v85_routes
app.include_router(v85_routes(authenticate))

# AURORA_V86_REASONING
from server.v86_reasoning import routes as v86_routes
app.include_router(v86_routes(authenticate))

# AURORA_V87_RESEARCH
from server.v87_research import routes as v87_routes
app.include_router(v87_routes(authenticate))

# AURORA_V88_MEMORY
from server.v88_memory import routes as v88_routes
app.include_router(v88_routes(authenticate))

# AURORA_V881_MEMORY_REASONING
from server.v881_memory_reasoning import routes as v881_routes
app.include_router(v881_routes(authenticate))

# AURORA_V888_GUARDIAN
from server.core_stream import routes as core_stream_routes
app.include_router(core_stream_routes(authenticate, MODELS, capacity, stats, OLLAMA))  # token streaming lane (separate route)
from server.v888_guardian import Guardian, routes as guardian_routes
app.include_router(guardian_routes(authenticate))
app.add_middleware(Guardian)

# AURORA_V889_PHOENIX
from server.v889_phoenix import routes as phoenix_routes
app.include_router(phoenix_routes(authenticate))

# AURORA_V90_RC0
from server.v90_inventory import routes as universal_inventory_routes
app.include_router(universal_inventory_routes(authenticate, app))

# AURORA_ADMIN_API (dashboard administration; localhost only, admin session + CSRF + Origin; never reachable via the gateway/tunnel)
from server import admin_api
app.include_router(admin_api.routes(API_KEY, lambda: {"version": APP_VERSION, "started_at": STARTED_AT, "uptime_s": round(time.monotonic() - START_TIME)}))
