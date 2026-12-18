"""DEV-ONLY test runtime: an Ollama-shaped HTTP server (only the two endpoints Aurora Core uses: GET /api/tags and
POST /v1/chat/completions) backed by llama-cpp-python and REAL GGUF weights on CPU.

Label every result produced with it: "real weights, CPU, container, non-production runtime". It is not Ollama, it is
never installed on the Acer and never imported by the product. Core keeps its fixed address (127.0.0.1:11434).

  AURORA_GGUF_MAP='{"granite3.3:2b": "/path/granite.gguf", "qwen3:4b-instruct-2507-q4_K_M": "/path/Qwen3-4B.gguf"}' \
      python ops/dev/ollama_llamacpp_adapter.py [port]

Known differences from production: the Qwen3 file used in tests may be the hybrid Qwen3-4B, not the 2507 instruct
build the Acer serves; for it the adapter appends Qwen3's documented "/no_think" switch and strips any <think> block.
"""
import json, os, re, select, socket, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from llama_cpp import Llama

MAP = json.loads(os.environ["AURORA_GGUF_MAP"])
CTX = int(os.environ.get("AURORA_GGUF_CTX", "4096"))
_models = {}; _lock = threading.Lock(); STATS = {"requests": 0}


def _load(name):
    if name not in _models:
        _models.clear()                                          # one model resident at a time (RAM)
        _models[name] = Llama(model_path=MAP[name], n_ctx=CTX, n_threads=os.cpu_count(), verbose=False, seed=0)
    return _models[name]


def _gone(sock):
    """True when the caller closed the connection (Ollama also stops generating then)."""
    try:
        r, _, _ = select.select([sock], [], [], 0)
        return bool(r) and sock.recv(1, socket.MSG_PEEK) == b""
    except OSError:
        return True


def _run(b, sock):
    name = b["model"]; msgs = [dict(m) for m in b["messages"]]
    qwen3 = "qwen3" in name.lower()
    if qwen3 and msgs and msgs[-1]["role"] == "user": msgs[-1]["content"] = str(msgs[-1]["content"]) + " /no_think"
    with _lock:
        if _gone(sock): return None
        llm = _load(name); t0 = time.monotonic(); parts = []; finish = "stop"
        for ch in llm.create_chat_completion(messages=msgs, max_tokens=min(int(b.get("max_tokens") or 512), 1024), stream=True,
                                             temperature=float(b.get("temperature", 0.2)), seed=int(b.get("seed", 0))):
            c0 = ch["choices"][0]; parts.append(c0["delta"].get("content") or ""); finish = c0.get("finish_reason") or finish
            if len(parts) % 8 == 0 and _gone(sock):
                STATS["aborted"] = STATS.get("aborted", 0) + 1; return None          # stop generating for a caller that left
        secs = round(time.monotonic() - t0, 2)
    c = "".join(parts)
    if qwen3: c = re.sub(r"<think>.*?</think>\s*", "", c, flags=re.S)
    ptoks = len(llm.tokenize(" ".join(str(m.get("content") or "") for m in msgs).encode(), add_bos=False))   # approximate: no chat-template tokens
    ctoks = len(parts)
    STATS["requests"] += 1
    return {"id": "chatcmpl-adapter", "object": "chat.completion", "created": int(time.time()), "model": name,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": c.strip()}, "finish_reason": finish}],
            "usage": {"prompt_tokens": ptoks, "completion_tokens": ctoks, "total_tokens": ptoks + ctoks},
            "x_adapter": {"runtime": "llama-cpp-python (dev adapter)", "file": os.path.basename(MAP[name]), "seconds": secs,
                          "note": "prompt_tokens approximate (message text only); completion_tokens = streamed chunks"}}


def _stream(b, h):
    """stream=true: OpenAI chat.completion.chunk SSE like Ollama's /v1 endpoint (role chunk, content chunks, finish chunk,
    a usage chunk with empty choices when stream_options.include_usage, then [DONE]). Stops generating when the caller leaves."""
    name = b["model"]; msgs = [dict(m) for m in b["messages"]]; qwen3 = "qwen3" in name.lower()
    if qwen3 and msgs and msgs[-1]["role"] == "user": msgs[-1]["content"] = str(msgs[-1]["content"]) + " /no_think"
    base = {"id": "chatcmpl-adapter", "object": "chat.completion.chunk", "created": int(time.time()), "model": name}
    def send(obj):
        h.wfile.write(b"data: " + (obj if isinstance(obj, bytes) else json.dumps(obj).encode()) + b"\n\n"); h.wfile.flush()
    with _lock:
        if _gone(h.connection): return
        llm = _load(name)
        h.send_response(200); h.send_header("Content-Type", "text/event-stream"); h.send_header("Cache-Control", "no-cache"); h.end_headers()
        try:
            send({**base, "choices": [{"index": 0, "delta": {"role": "assistant", "content": ""}, "finish_reason": None}]})
            n = 0; finish = "stop"; held = ""; thinking = None
            for ch in llm.create_chat_completion(messages=msgs, max_tokens=min(int(b.get("max_tokens") or 512), 1024), stream=True,
                                                 temperature=float(b.get("temperature", 0.2)), seed=int(b.get("seed", 0))):
                c0 = ch["choices"][0]; piece = c0["delta"].get("content") or ""; finish = c0.get("finish_reason") or finish; n += 1
                if qwen3 and thinking is not False:                   # drop a leading <think>...</think> block (Qwen3 hybrid)
                    held += piece
                    if thinking is None and len(held.lstrip()) >= 7: thinking = held.lstrip().startswith("<think>")
                    if thinking is None: continue
                    if thinking:
                        if "</think>" not in held: continue
                        held = held.split("</think>", 1)[1].lstrip()
                    piece, held, thinking = held, "", False
                if piece: send({**base, "choices": [{"index": 0, "delta": {"content": piece}, "finish_reason": None}]})
                if n % 4 == 0 and _gone(h.connection): raise BrokenPipeError()
            if held: send({**base, "choices": [{"index": 0, "delta": {"content": held}, "finish_reason": None}]})
            send({**base, "choices": [{"index": 0, "delta": {}, "finish_reason": finish}]})
            if (b.get("stream_options") or {}).get("include_usage"):
                pt = len(llm.tokenize(" ".join(str(m.get("content") or "") for m in msgs).encode(), add_bos=False))
                send({**base, "choices": [], "usage": {"prompt_tokens": pt, "completion_tokens": n, "total_tokens": pt + n}})
            send(b"[DONE]"); STATS["requests"] += 1; STATS["streams"] = STATS.get("streams", 0) + 1
        except (BrokenPipeError, ConnectionResetError):
            STATS["aborted"] = STATS.get("aborted", 0) + 1                 # the caller left: generation stopped


class H(BaseHTTPRequestHandler):                                # stdlib only: no web framework in the adapter
    def _out(self, code, obj):
        b = json.dumps(obj).encode(); self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        if self.path == "/api/tags": return self._out(200, {"models": [{"name": n} for n in MAP]})
        if self.path == "/x/adapter-stats": return self._out(200, dict(STATS))      # dev-only: completed and aborted generations
        self._out(404, {"error": "not found"})

    def do_POST(self):
        if self.path != "/v1/chat/completions": return self._out(404, {"error": "not found"})
        b = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"{}")
        if b.get("model") not in MAP: return self._out(404, {"error": {"message": "model not found"}})
        if b.get("stream") is True: return _stream(b, self)
        try:
            r = _run(b, self.connection)
            if r is not None: self._out(200, r)
        except (BrokenPipeError, ConnectionResetError): pass       # the caller went away (cancel)

    def log_message(self, *a): pass


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 11434), H).serve_forever()
