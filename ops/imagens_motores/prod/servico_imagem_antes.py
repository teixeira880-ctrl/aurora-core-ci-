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
    _pipe = None; globals()['_i2i'] = None; gc.collect(); torch.cuda.empty_cache()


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


_i2i = None
def editar(prompt, imagem_b64, w, h, forca):
    """img2img com os mesmos pesos do Z-Image-Turbo (sem modelo novo)."""
    global _ultimo, _i2i
    from PIL import Image
    src = Image.open(io.BytesIO(base64.b64decode(imagem_b64))).convert("RGB")
    if not w or not h:
        w, h = src.size; k = min(1.0, 1536 / max(w, h)); w, h = int(w * k), int(h * k)
    w, h = max(256, min(int(w) // 16 * 16, 1536)), max(256, min(int(h) // 16 * 16, 1536))
    src = src.resize((w, h))
    with _lock:
        if _pipe is None: _carregar()
        if _i2i is None:
            import diffusers
            cls = getattr(diffusers, "ZImageImg2ImgPipeline", None)
            _i2i = cls(**_pipe.components) if cls else diffusers.AutoPipelineForImage2Image.from_pipe(_pipe)
        _ultimo = time.time()
        steps = max(9, int(round(9 / max(0.2, forca))))      # o turbo faz ~9 passos efetivos
        img = _i2i(prompt=prompt, image=src, strength=forca, guidance_scale=0.0, num_inference_steps=steps,
                   width=w, height=h, generator=torch.Generator("cpu").manual_seed(int(time.time()))).images[0]
        _ultimo = time.time()
    b = io.BytesIO(); img.save(b, "JPEG", quality=92)
    return base64.b64encode(b.getvalue()).decode(), w, h


class H(BaseHTTPRequestHandler):
    def _json(self, code, d):
        b = json.dumps(d).encode(); self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        self._json(200, {"ok": True, "carregado": _pipe is not None})
    def do_POST(self):
        if self.path == "/editar":
            try:
                d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"{}")
                t0 = time.time(); f = min(0.95, max(0.15, float(d.get("forca", 0.55))))
                b64, w, h = editar(str(d.get("prompt", ""))[:2000], d["imagem_base64"], d.get("largura"), d.get("altura"), f)
                return self._json(200, {"formato": "jpeg", "base64": b64, "largura": w, "altura": h, "tempo_s": round(time.time() - t0, 1)})
            except torch.cuda.OutOfMemoryError:
                with _lock: _libertar()
                return self._json(503, {"erro": "GPU sem memória livre neste momento"})
            except Exception as e:
                return self._json(500, {"erro": "%s: %s" % (type(e).__name__, str(e)[:200])})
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
