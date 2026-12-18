"""SIMULATED Ollama for phase-2 tests: chat (with a regex 'parser' persona for JSON tasks), embeddings, vision generate, SLOWFOREVER."""
import asyncio, json, os, re
from fastapi import FastAPI, Request
import uvicorn
app = FastAPI(); DELAY = float(os.environ.get("STUB_DELAY", "0.3"))
@app.get("/api/tags")
async def tags(): return {"models": [{"name": "granite3.3:2b"}, {"name": "qwen3:4b-instruct-2507-q4_K_M"}, {"name": "bge-m3:latest"}, {"name": "qwen3-vl:4b-instruct-q4_K_M"}]}
def num(rx, t):
    m = re.search(rx, t, re.I); return float(m.group(1).replace(",", ".")) if m else None
@app.post("/v1/chat/completions")
async def chat(r: Request):
    b = await r.json(); await asyncio.sleep(DELAY)
    msgs = b["messages"]; sysm = msgs[0]["content"] if msgs[0]["role"] == "system" else ""; user = msgs[-1]["content"]
    if "SLOWFOREVER" in json.dumps(b): await asyncio.sleep(60)
    if "Extract area_m2" in sysm:
        out = json.dumps({"area_m2": num(r"(\d+(?:[.,]\d+)?)\s*(?:m2|m²)", user), "thickness_cm": num(r"(\d+(?:[.,]\d+)?)\s*cm", user), "extra_percent": num(r"(\d+(?:[.,]\d+)?)\s*%", user) or 0})
    elif "derivative or integral" in sysm:
        out = json.dumps({"operation": "derivative", "nodes": [0, 1, 2], "values": [0, 1, 4], "point": 1, "bounds": None, "order": 1})
    elif "Extract the requested fields" in sysm:
        out = json.dumps({"area_m2": num(r"area is (\d+)", user), "thickness_cm": num(r"thickness is (\d+)", user), "invented": 999})
    elif "numbered passages" in sysm:
        q = re.search(r"\[1\] (.*)", user); out = ("Segundo o documento: " + q.group(1) + " [1]") if q else "INSUFFICIENT"
    else: out = "ok:" + user[:20]
    return {"id": "x", "model": b["model"], "choices": [{"index": 0, "message": {"role": "assistant", "content": out}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 5, "completion_tokens": 3, "total_tokens": 8}}
@app.post("/api/embed")
async def embed(r: Request):
    b = await r.json(); return {"model": "bge-m3", "embeddings": [[(i % 7) / 10.0] * 1024 for i, _ in enumerate(b["input"])], "prompt_eval_count": 4}
@app.post("/api/generate")
async def gen(r: Request):
    return {"model": "qwen3-vl", "response": "TOTAL VOLUME 46.224 M3", "done": True, "done_reason": "stop"}
uvicorn.run(app, host="127.0.0.1", port=11434, log_level="warning")
