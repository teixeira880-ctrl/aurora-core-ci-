"""Ponte Ollama → vLLM para os modelos servidos pelo vLLM (por omissão qwen4:latest).
Fala a API do Ollama (/api/chat, /api/generate) e a OpenAI (/v1/chat/completions); tudo o resto, e os outros modelos, segue para o Ollama.
Se o vLLM falhar (desligado, a arrancar, 5xx), o pedido segue para o Ollama — o utilizador não nota (o Ollama carrega o modelo)."""
import http.client, json, os, time, threading, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
OLLAMA = ("127.0.0.1", 11434)
VLLM = ("127.0.0.1", int(os.environ.get("PONTE_VLLM_PORTA", "8802")))
MODELOS = set((os.environ.get("PONTE_MODELOS") or "qwen4:latest").split(","))
PORTA = int(os.environ.get("PONTE_PORTA", "11437"))
SEM_RESERVA = os.environ.get("PONTE_SEM_RESERVA") == "1"   # ensaios: não cair para o Ollama
CONT = {"vllm": 0, "ollama": 0, "reserva": 0, "erros_vllm": 0}; LOCK = threading.Lock()
SALTA = {"connection", "keep-alive", "transfer-encoding", "content-length", "host"}

def conta(k):
    with LOCK: CONT[k] += 1

def vllm(corpo, timeout=900):
    c = http.client.HTTPConnection(*VLLM, timeout=timeout)
    c.request("POST", "/v1/chat/completions", body=json.dumps(corpo).encode(), headers={"Content-Type": "application/json"})
    r = c.getresponse(); d = r.read(); c.close()
    if r.status >= 500: raise RuntimeError("vllm %d" % r.status)
    return r.status, json.loads(d)

def pensar(corpo, nivel):
    """think/reasoning_effort do Ollama → chat_template_kwargs do vLLM."""
    if nivel is None: return
    if nivel in (False, "none", "off", "false"): corpo["chat_template_kwargs"] = {**corpo.get("chat_template_kwargs", {}), "enable_thinking": False}
    elif nivel is True: corpo["chat_template_kwargs"] = {**corpo.get("chat_template_kwargs", {}), "enable_thinking": True}
    else: corpo["chat_template_kwargs"] = {**corpo.get("chat_template_kwargs", {}), "enable_thinking": True, "reasoning_effort": nivel}

def de_openai(j):
    """/v1/chat/completions vindo do core (formato OpenAI do Ollama) → vLLM."""
    c = dict(j); c.pop("stream", None); c.pop("keep_alive", None); c.pop("options", None)
    pensar(c, c.pop("reasoning_effort", None))
    if isinstance(c.get("think"), (bool, str)): pensar(c, c.pop("think"))
    return c

def de_nativo(j, gerar=False):
    """/api/chat ou /api/generate (Ollama) → corpo OpenAI para o vLLM."""
    o = j.get("options") or {}; msgs = []
    if gerar:
        if j.get("system"): msgs.append({"role": "system", "content": j["system"]})
        u = {"role": "user", "content": j.get("prompt") or ""}
        if j.get("images"): u["images"] = j["images"]
        fonte = msgs + [u]
    else: fonte = j.get("messages") or []
    for m in fonte:
        n = {"role": m.get("role", "user")}
        if m.get("images"):
            n["content"] = ([{"type": "text", "text": m.get("content") or ""}] if m.get("content") else []) + \
                [{"type": "image_url", "image_url": {"url": i if str(i).startswith("data:") else "data:image/png;base64," + i}} for i in m["images"]]
        else: n["content"] = m.get("content") or ""
        if m.get("tool_calls"):
            n["tool_calls"] = [{"id": "c%d" % k, "type": "function", "function": {"name": t["function"]["name"],
                "arguments": t["function"]["arguments"] if isinstance(t["function"].get("arguments"), str) else json.dumps(t["function"].get("arguments") or {}, ensure_ascii=False)}}
                for k, t in enumerate(m["tool_calls"])]
        if n["role"] == "tool": n["tool_call_id"] = m.get("tool_call_id") or "c0"
        msgs.append(n)
    c = {"model": j["model"], "messages": msgs}
    if "temperature" in o: c["temperature"] = o["temperature"]
    if "top_p" in o: c["top_p"] = o["top_p"]
    if "top_k" in o: c["top_k"] = o["top_k"]
    if "seed" in o: c["seed"] = o["seed"]
    if o.get("num_predict", -1) and o.get("num_predict", -1) > 0: c["max_tokens"] = o["num_predict"]
    if o.get("stop"): c["stop"] = o["stop"]
    if j.get("tools"): c["tools"] = j["tools"]
    f = j.get("format")
    if f == "json": c["response_format"] = {"type": "json_object"}
    elif isinstance(f, dict): c["response_format"] = {"type": "json_schema", "json_schema": {"name": "saida", "schema": f, "strict": True}}
    pensar(c, j.get("think"))
    return c

def para_nativo(j, r, gerar=False):
    ch = (r.get("choices") or [{}])[0]; m = ch.get("message") or {}; u = r.get("usage") or {}
    base = {"model": j["model"], "created_at": datetime.datetime.utcnow().isoformat() + "Z", "done": True,
            "done_reason": ch.get("finish_reason") or "stop", "prompt_eval_count": u.get("prompt_tokens", 0), "eval_count": u.get("completion_tokens", 0),
            "total_duration": 0}
    if gerar:
        base["response"] = m.get("content") or ""
        if m.get("reasoning_content") or m.get("reasoning"): base["thinking"] = m.get("reasoning_content") or m.get("reasoning")
        return base
    msg = {"role": "assistant", "content": m.get("content") or ""}
    if m.get("reasoning_content") or m.get("reasoning"): msg["thinking"] = m.get("reasoning_content") or m.get("reasoning")
    if m.get("tool_calls"):
        tc = []
        for t in m["tool_calls"]:
            a = t["function"].get("arguments")
            try: a = json.loads(a) if isinstance(a, str) else a
            except ValueError: a = {}
            tc.append({"function": {"name": t["function"]["name"], "arguments": a}})
        msg["tool_calls"] = tc
    base["message"] = msg; return base


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass

    def _json(self, st, d, ndjson=False):
        b = json.dumps(d, ensure_ascii=False).encode() + (b"\n" if ndjson else b"")
        self.send_response(st); self.send_header("Content-Type", "application/x-ndjson" if ndjson else "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def _ollama(self, metodo, corpo):
        try:
            c = http.client.HTTPConnection(*OLLAMA, timeout=900)
            h = {k: v for k, v in self.headers.items() if k.lower() not in SALTA}
            if corpo is not None: h["Content-Length"] = str(len(corpo))
            c.request(metodo, self.path, body=corpo, headers=h); r = c.getresponse()
            self.send_response(r.status)
            for k, v in r.getheaders():
                if k.lower() not in SALTA: self.send_header(k, v)
            if r.getheader("Content-Length") is not None:
                d = r.read(); self.send_header("Content-Length", str(len(d))); self.end_headers(); self.wfile.write(d)
            else:
                self.send_header("Transfer-Encoding", "chunked"); self.end_headers()
                while True:
                    b = r.read1(65536)
                    if not b: break
                    self.wfile.write(b"%x\r\n%s\r\n" % (len(b), b)); self.wfile.flush()
                self.wfile.write(b"0\r\n\r\n")
            c.close()
        except Exception as e:
            self._json(502, {"error": "ollama: %s" % type(e).__name__})

    def _tratar(self, metodo):
        n = int(self.headers.get("Content-Length") or 0); corpo = self.rfile.read(n) if n else None
        if metodo == "GET" and self.path == "/ponte/estado":
            return self._json(200, {"modelos_vllm": sorted(MODELOS), **CONT})
        j = {}
        if metodo == "POST" and corpo:
            try: j = json.loads(corpo)
            except ValueError: j = {}
        if metodo == "POST" and j.get("model") in MODELOS and self.path.split("?")[0] in ("/v1/chat/completions", "/api/chat", "/api/generate"):
            p = self.path.split("?")[0]
            if p == "/api/generate" and not j.get("prompt") and not j.get("images"):   # aquecer/descarregar: o vLLM já está carregado
                return self._json(200, {"model": j["model"], "created_at": datetime.datetime.utcnow().isoformat() + "Z", "response": "", "done": True, "done_reason": "load"})
            try:
                if p == "/v1/chat/completions":
                    st, r = vllm(de_openai(j)); conta("vllm")
                    if j.get("stream"):   # o core nunca pede stream; resposta única em SSE por compatibilidade
                        b = ("data: " + json.dumps({**r, "object": "chat.completion.chunk", "choices": [{"index": 0, "delta": (r["choices"][0]["message"]), "finish_reason": r["choices"][0].get("finish_reason")}]}, ensure_ascii=False) + "\n\ndata: [DONE]\n\n").encode()
                        self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b); return
                    return self._json(st, r)
                st, r = vllm(de_nativo(j, gerar=(p == "/api/generate"))); conta("vllm")
                if st >= 400: return self._json(st, {"error": json.dumps(r)[:500]})
                return self._json(200, para_nativo(j, r, gerar=(p == "/api/generate")), ndjson=bool(j.get("stream", True)) and p != "/v1/chat/completions")
            except Exception as e:
                conta("erros_vllm")
                if SEM_RESERVA: return self._json(502, {"error": "vllm: %s" % str(e)[:200]})
                conta("reserva")
        else: conta("ollama")
        self._ollama(metodo, corpo)

    def do_GET(self): self._tratar("GET")
    def do_POST(self): self._tratar("POST")
    def do_DELETE(self): self._tratar("DELETE")
    def do_HEAD(self): self._tratar("HEAD")


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", PORTA), H).serve_forever()
