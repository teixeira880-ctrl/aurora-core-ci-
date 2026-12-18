"""SIMULATED ollama: `ollama serve` on port from FAKE_OLLAMA_PORT. Tracks loaded models; /api/generate keep_alive=0 unloads."""
import os, sys
from fastapi import FastAPI, Request
import uvicorn
import asyncio
app = FastAPI(); LOADED = ["qwen3:4b"]
DELAY = float(os.environ.get("FAKE_OLLAMA_DELAY", "0")); HANG = os.environ.get("FAKE_OLLAMA_HANG") == "1"       # HANG: port open, HTTP never answers (process alive != functional server)
@app.middleware("http")
async def slow(request, call_next):
    if HANG: await asyncio.sleep(3600)
    if DELAY and request.url.path == "/api/tags": await asyncio.sleep(DELAY)
    return await call_next(request)
@app.get("/api/tags")
async def tags(): return {"models": [{"name": "qwen3:4b"}]}
@app.get("/api/version")
async def v(): return {"version": "0.0-sim"}
@app.get("/api/ps")
async def ps(): return {"models": [{"name": m} for m in LOADED]}
@app.post("/api/generate")
async def g(r: Request):
    b = await r.json()
    if b.get("keep_alive") == 0 and b.get("model") in LOADED: LOADED.remove(b["model"])
    return {"done": True}
uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("FAKE_OLLAMA_PORT", "21434")), log_level="warning")
