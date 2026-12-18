"""Aurora — gerador de imagens local (Z-Image-Turbo 6B, Apache-2.0, sem registo no Hugging Face), só em 127.0.0.1:8793.
Carrega o modelo no primeiro pedido (bf16, partes passam para a GPU só quando são precisas) e liberta-o após 10 min sem uso.
(O FLUX.1-schnell passou a exigir conta e aceitação de termos no Hugging Face, por isso foi substituído.)"""
import base64, gc, io, json, threading, time, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import torch

REPO = os.environ.get("AURORA_IMG_REPO", "Tongyi-MAI/Z-Image-Turbo")
OCIOSO = int(os.environ.get("AURORA_IMG_OCIOSO", "600"))
_pipe, _ultimo, _lock = None, 0.0, threading.Lock()


def _carregar():
    global _pipe
    from diffusers import ZImagePipeline
    _pipe = ZImagePipeline.from_pretrained(REPO, torch_dtype=torch.bfloat16)
    _pipe.enable_model_cpu_offload()     # convive com o modelo de texto (Ollama) e o gerador de vídeo


def _libertar():
    global _pipe
    _pipe = None; gc.collect(); torch.cuda.empty_cache()


def _vigia():
    while True:
        time.sleep(30)
        with _lock:
            if _pipe is not None and time.time() - _ultimo > OCIOSO: _libertar()


def gerar(prompt, w, h):
    global _ultimo
    with _lock:
        if _pipe is None: _carregar()
        _ultimo = time.time()
        img = _pipe(prompt=prompt, guidance_scale=0.0, num_inference_steps=9,   # 9 passos = 8 avaliações (modelo «turbo»)
                    width=w, height=h, generator=torch.Generator("cpu").manual_seed(int(time.time()))).images[0]
        _ultimo = time.time()
    b = io.BytesIO(); img.save(b, "JPEG", quality=90)
    return base64.b64encode(b.getvalue()).decode()


class H(BaseHTTPRequestHandler):
    def _json(self, code, d):
        b = json.dumps(d).encode(); self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        self._json(200, {"ok": True, "carregado": _pipe is not None})
    def do_POST(self):
        if self.path != "/gerar": return self._json(404, {"erro": "not found"})
        try:
            d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"{}")
            w, h = int(d.get("largura", 1024)) // 16 * 16, int(d.get("altura", 1024)) // 16 * 16
            w, h = max(256, min(w, 1536)), max(256, min(h, 1536))
            t0 = time.time(); b64 = gerar(str(d.get("prompt", ""))[:2000], w, h)
            self._json(200, {"formato": "jpeg", "base64": b64, "tempo_s": round(time.time() - t0, 1)})
        except torch.cuda.OutOfMemoryError:
            with _lock: _libertar()
            self._json(503, {"erro": "GPU sem memória livre neste momento"})
        except Exception as e:
            self._json(500, {"erro": "%s: %s" % (type(e).__name__, str(e)[:200])})
    def log_message(self, *a): pass


if __name__ == "__main__":
    threading.Thread(target=_vigia, daemon=True).start()
    ThreadingHTTPServer(("127.0.0.1", 8793), H).serve_forever()
