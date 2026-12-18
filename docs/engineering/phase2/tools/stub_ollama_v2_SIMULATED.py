"""SIMULATED Ollama for integration runs AFTER the F02 contract change. It is NOT a model and proves nothing about model
quality. It loads aurora_unified/tests/stub_ollama_SIMULATED.py unchanged and adds one behaviour: the new concrete
schema (calc_inputs.LLM_SCHEMA: value and unit copied as written). Everything else is answered by the original stub.
Run: python -B stub_ollama_v2_SIMULATED.py   (listens on 127.0.0.1:11434 like the original)
"""
import json, re
from pathlib import Path
import uvicorn

SRC = Path(__file__).resolve().parents[4] / "aurora_unified" / "tests" / "stub_ollama_SIMULATED.py"
_code = SRC.read_text(encoding="utf-8").replace('uvicorn.run(app, host="127.0.0.1", port=11434, log_level="warning")', "")
ns = {"__name__": "stub_v1"}; exec(compile(_code, str(SRC), "exec"), ns)
inner = ns["app"]
MARK = "Copy each value and unit exactly as written"
NUM = r"(\d+(?:[.,]\d+)?)"


def _q(rx, text):
    m = re.search(rx, text, re.I)
    return {"value": m.group(1), "unit": m.group(2).replace("²", "2")} if m else None


def answer_v2(user):
    """Scripted reading AS WRITTEN (no conversion). Deliberately simple: a disagreement makes Aurora abstain, never compute."""
    area = _q(NUM + r"\s*(m2|m²)", user)
    thick = _q(r"(?:espessura|thickness)[^0-9]{0,15}" + NUM + r"\s*(mm|cm|m)(?![2²3³])", user) or _q(NUM + r"\s*(mm|cm|m)(?![2²3³])\s*de\s*espessura", user)
    waste = _q(NUM + r"\s*(%)", user)
    return {"area": area, "thickness": thick, "length": None, "width": None, "waste": waste}


import asyncio, os
VISION_DELAY = float(os.environ.get("STUB_VISION_DELAY", "0"))   # simulated slow vision model (/api/generate); 0 = original behaviour
SIM = {"inflight": 0, "max_inflight": 0, "served": 0}   # effective concurrency as seen by the (simulated) model server


async def app(scope, receive, send):
    if scope["type"] == "http" and scope["path"] == "/_sim/stats":
        if scope["method"] == "DELETE": SIM.update(max_inflight=SIM["inflight"], served=0)
        out = json.dumps(SIM).encode()
        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json")]})
        await send({"type": "http.response.body", "body": out}); return
    if scope["type"] == "http" and scope["method"] == "POST":
        SIM["inflight"] += 1; SIM["max_inflight"] = max(SIM["max_inflight"], SIM["inflight"])
        try:
            if scope["path"] == "/api/generate" and VISION_DELAY: await asyncio.sleep(VISION_DELAY)
            return await _app(scope, receive, send)
        finally: SIM["inflight"] -= 1; SIM["served"] += 1
    return await _app(scope, receive, send)


async def _app(scope, receive, send):
    if scope["type"] == "http" and scope["method"] == "POST" and scope["path"] == "/v1/chat/completions":
        body = b""; more = True
        while more:
            m = await receive(); body += m.get("body", b""); more = m.get("more_body", False)
        b = json.loads(body or b"{}"); msgs = b.get("messages") or []
        sysm = msgs[0]["content"] if msgs and msgs[0].get("role") == "system" else ""
        if MARK in sysm:
            content = json.dumps(answer_v2(msgs[-1]["content"]))
            out = json.dumps({"id": "sim", "object": "chat.completion", "model": b.get("model"), "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": content}}],
                              "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}).encode()
            await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(out)).encode())]})
            await send({"type": "http.response.body", "body": out}); return
        sent = False
        async def replay():
            nonlocal sent
            if sent: return {"type": "http.disconnect"}
            sent = True; return {"type": "http.request", "body": body, "more_body": False}
        return await inner(scope, replay, send)
    return await inner(scope, receive, send)


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=11434, log_level="warning")
