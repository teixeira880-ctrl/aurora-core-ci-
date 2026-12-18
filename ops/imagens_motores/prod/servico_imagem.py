"""Aurora — gerador de imagens local (Z-Image-Turbo 6B, Apache-2.0, sem registo no Hugging Face), só em 127.0.0.1:8793.
Carrega o modelo no primeiro pedido (bf16, partes passam para a GPU só quando são precisas) e liberta-o após 10 min sem uso.
(O FLUX.1-schnell passou a exigir conta e aceitação de termos no Hugging Face, por isso foi substituído.)
Edição de fotos (12/12/2026): FLUX.2 klein 4B (Apache-2.0) em /opt/aurora-img/modelos/FLUX.2-klein-4B — mantém a pessoa/objeto
e muda só o pedido (teste: 0,9 s, muito melhor que o img2img). Se o klein falhar, usa o img2img do Z-Image como antes."""
import base64, gc, io, json, threading, time, os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import torch

REPO = os.environ.get("AURORA_IMG_REPO", "Tongyi-MAI/Z-Image-Turbo")
OCIOSO = int(os.environ.get("AURORA_IMG_OCIOSO", "600"))
KLEIN = os.environ.get("AURORA_IMG_KLEIN", "/opt/aurora-img/modelos/FLUX.2-klein-4B")
_pipe, _ultimo, _lock = None, 0.0, threading.Lock()
_klein = None


def _carregar():
    global _pipe
    from diffusers import ZImagePipeline
    _pipe = ZImagePipeline.from_pretrained(REPO, torch_dtype=torch.bfloat16)
    _pipe.enable_model_cpu_offload()     # convive com o modelo de texto (Ollama) e o gerador de vídeo


def _libertar():
    global _pipe
    _pipe = None; globals()['_i2i'] = None; globals()['_klein'] = None; gc.collect(); torch.cuda.empty_cache()


def _vigia():
    while True:
        time.sleep(30)
        with _lock:
            if (_pipe is not None or _klein is not None) and time.time() - _ultimo > OCIOSO: _libertar()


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
def _editar_klein(prompt, src, w, h):
    global _klein
    if _klein is None:
        from diffusers import Flux2KleinPipeline
        _klein = Flux2KleinPipeline.from_pretrained(KLEIN, torch_dtype=torch.bfloat16)
        _klein.enable_model_cpu_offload()   # convive com o Ollama, o Z-Image e o vídeo
    return _klein(prompt=prompt, image=[src], height=h, width=w, num_inference_steps=4, guidance_scale=1.0,
                  generator=torch.Generator("cpu").manual_seed(int(time.time()))).images[0]


def editar(prompt, imagem_b64, w, h, forca, motor="auto"):
    """Edição: FLUX.2 klein 4B (por omissão, se instalado); img2img do Z-Image-Turbo como recurso ou com motor='zimage'."""
    global _ultimo, _i2i
    from PIL import Image
    src = Image.open(io.BytesIO(base64.b64decode(imagem_b64))).convert("RGB")
    if not w or not h:
        w, h = src.size; k = min(1.0, 1536 / max(w, h)); w, h = int(w * k), int(h * k)
    w, h = max(256, min(int(w) // 16 * 16, 1536)), max(256, min(int(h) // 16 * 16, 1536))
    src = src.resize((w, h)); usado = "zimage"
    with _lock:
        _ultimo = time.time(); img = None
        if motor != "zimage" and os.path.isdir(KLEIN):
            try: img = _editar_klein(prompt, src, w, h); usado = "klein4b"
            except torch.cuda.OutOfMemoryError: raise
            except Exception as e:
                print("klein falhou, uso Z-Image:", type(e).__name__, str(e)[:200], flush=True)
        if img is None:
            if _pipe is None: _carregar()
            if _i2i is None:
                import diffusers
                cls = getattr(diffusers, "ZImageImg2ImgPipeline", None)
                _i2i = cls(**_pipe.components) if cls else diffusers.AutoPipelineForImage2Image.from_pipe(_pipe)
            steps = max(9, int(round(9 / max(0.2, forca))))      # o turbo faz ~9 passos efetivos
            img = _i2i(prompt=prompt, image=src, strength=forca, guidance_scale=0.0, num_inference_steps=steps,
                       width=w, height=h, generator=torch.Generator("cpu").manual_seed(int(time.time()))).images[0]
        _ultimo = time.time()
    b = io.BytesIO(); img.save(b, "JPEG", quality=92)
    return base64.b64encode(b.getvalue()).decode(), w, h, usado


class H(BaseHTTPRequestHandler):
    def _json(self, code, d):
        b = json.dumps(d).encode(); self.send_response(code); self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        self._json(200, {"ok": True, "carregado": _pipe is not None, "klein": _klein is not None, "klein_instalado": os.path.isdir(KLEIN)})
    def do_POST(self):
        if self.path == "/editar":
            try:
                d = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"{}")
                t0 = time.time(); f = min(0.95, max(0.15, float(d.get("forca", 0.55))))
                b64, w, h, usado = editar(str(d.get("prompt", ""))[:2000], d["imagem_base64"], d.get("largura"), d.get("altura"), f, str(d.get("motor", "auto")))
                return self._json(200, {"formato": "jpeg", "base64": b64, "largura": w, "altura": h, "motor": usado, "tempo_s": round(time.time() - t0, 1)})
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
