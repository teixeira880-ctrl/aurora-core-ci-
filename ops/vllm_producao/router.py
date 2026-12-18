"""Router de modelos da Aurora (127.0.0.1:11436): o núcleo fala com ele como se fosse o Ollama.
- POST /v1/chat/completions de um modelo servido pelo vLLM (aurora-4b) e sem stream → vLLM (127.0.0.1:8799), ~10x débito em paralelo;
  se o vLLM falhar (desligado, a arrancar, erro 5xx), o mesmo pedido segue para o Ollama — o utilizador não nota.
- Tudo o resto (outros modelos, /api/*, stream) → Ollama (127.0.0.1:11434), sem alterações."""
import http.client, json, os, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
OLLAMA = ("127.0.0.1", int(os.environ.get("ROUTER_OLLAMA_PORTA", "11434"))); VLLM = ("127.0.0.1", 8799)
MODELOS_VLLM = set((os.environ.get("AURORA_VLLM_MODELOS") or "aurora-4b").split(","))
CONT = {"vllm": 0, "ollama": 0, "reserva": 0}; LOCK = threading.Lock()
SALTA = {"connection", "keep-alive", "transfer-encoding", "content-length", "host"}


def conta(k):
    with LOCK: CONT[k] += 1


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a): pass

    def _enviar(self, alvo, metodo, corpo, timeout=600):
        c = http.client.HTTPConnection(*alvo, timeout=timeout)
        h = {k: v for k, v in self.headers.items() if k.lower() not in SALTA}
        if corpo is not None: h["Content-Length"] = str(len(corpo))
        c.request(metodo, self.path, body=corpo, headers=h); return c, c.getresponse()

    def _responder(self, c, r):
        self.send_response(r.status)
        for k, v in r.getheaders():
            if k.lower() not in SALTA: self.send_header(k, v)
        cl = r.getheader("Content-Length")
        if cl is not None:
            dados = r.read(); self.send_header("Content-Length", str(len(dados))); self.end_headers(); self.wfile.write(dados)
        else:   # stream: reenvia em blocos (chunked)
            self.send_header("Transfer-Encoding", "chunked"); self.end_headers()
            while True:
                b = r.read1(65536) if hasattr(r, "read1") else r.read(65536)
                if not b: break
                self.wfile.write(b"%x\r\n%s\r\n" % (len(b), b)); self.wfile.flush()
            self.wfile.write(b"0\r\n\r\n")
        c.close()

    def _tratar(self, metodo):
        n = int(self.headers.get("Content-Length") or 0); corpo = self.rfile.read(n) if n else None
        if metodo == "GET" and self.path == "/router/estado":
            d = json.dumps({"vllm_modelos": sorted(MODELOS_VLLM), **CONT}).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(d))); self.end_headers(); self.wfile.write(d); return
        if metodo == "POST" and self.path.startswith("/v1/chat/completions") and corpo:
            try: j = json.loads(corpo)
            except ValueError: j = {}
            if j.get("model") in MODELOS_VLLM and not j.get("stream"):
                try:
                    c, r = self._enviar(VLLM, metodo, corpo)
                    if r.status < 500:
                        conta("vllm"); return self._responder(c, r)
                    r.read(); c.close()
                except Exception: pass
                conta("reserva")
        else: conta("ollama")
        try:
            c, r = self._enviar(OLLAMA, metodo, corpo); self._responder(c, r)
        except Exception as e:
            d = json.dumps({"error": "ollama: %s" % type(e).__name__}).encode()
            self.send_response(502); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(d))); self.end_headers(); self.wfile.write(d)

    def do_GET(self): self._tratar("GET")
    def do_POST(self): self._tratar("POST")
    def do_DELETE(self): self._tratar("DELETE")
    def do_HEAD(self): self._tratar("HEAD")


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", 11436), H).serve_forever()
