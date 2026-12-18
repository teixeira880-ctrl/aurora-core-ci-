"""API de imagens compatível com OpenAI: POST /v1/images/generations e POST /v1/images/edits (img2img para renders).
Usa o serviço local de imagens (Z-Image-Turbo, Apache-2.0) em 127.0.0.1:8793."""
import sys
S = "/opt/aurora-img/servico_imagem.py"; A = "/opt/aurora/core/aurora_unified/app.py"
s = open(S).read(); a = open(A).read()
def tr(t, x, y):
    assert t.count(x) == 1, "padrão: " + x[:60]
    return t.replace(x, y)
if "/editar" not in s:
    s = tr(s, '''class H(BaseHTTPRequestHandler):''', '''_i2i = None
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


class H(BaseHTTPRequestHandler):''')
    s = tr(s, '''        if self.path != "/gerar": return self._json(404, {"erro": "not found"})''', '''        if self.path == "/editar":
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
        if self.path != "/gerar": return self._json(404, {"erro": "not found"})''')
    s = s.replace("_pipe = None; gc.collect()", "_pipe = None; globals()['_i2i'] = None; gc.collect()")
if "/v1/images/edits" not in a:
    a = tr(a, '''("POST", "/v1/documents/analyze"): "documents", ("POST", "/v1/images/analyze"): "vision",''',
           '''("POST", "/v1/documents/analyze"): "documents", ("POST", "/v1/images/analyze"): "vision",
          ("POST", "/v1/images/generations"): "chat", ("POST", "/v1/images/edits"): "vision",''')
    a = tr(a, '''UPLOAD = {"/v1/files", "/v1/documents/analyze", "/v1/images/analyze", "/v1/aurora/run", "/v1/tasks"}''',
           '''UPLOAD = {"/v1/files", "/v1/documents/analyze", "/v1/images/analyze", "/v1/aurora/run", "/v1/tasks", "/v1/images/edits"}''')
    a = tr(a, '''@app.post("/v1/aurora/run")''', '''# ---------------------------------------------------------------- imagens (formato OpenAI; motor local Z-Image-Turbo)
def _tamanho(v):
    try: w, h = [int(x) for x in str(v or "").lower().split("x")]; return w, h
    except Exception: return None, None


async def _img_servico(rota, dados):
    import httpx
    async with httpx.AsyncClient(timeout=600) as cli:
        r = await cli.post("http://127.0.0.1:8793/" + rota, json=dados)
    try: j = r.json()
    except ValueError: j = {}
    if r.status_code != 200 or not j.get("base64"):
        raise ApiError(503 if r.status_code == 503 else 502, "engine_unavailable", "Image engine: " + str(j.get("erro") or r.status_code)[:160])
    return {"created": int(time.time()), "data": [{"b64_json": j["base64"], "revised_prompt": dados.get("prompt", "")}],
            "model": "aurora-image", "output_format": "jpeg"}


@app.post("/v1/images/generations")
async def images_generations(request: Request):
    _ctx(request); b = await _json(request)
    p = str(b.get("prompt") or "").strip()
    if not p: raise ApiError(400, "invalid_request_error", "prompt is required")
    w, h = _tamanho(b.get("size") or "1024x1024")
    return JSONResponse(await _img_servico("gerar", {"prompt": p, "largura": w or 1024, "altura": h or 1024}))


@app.post("/v1/images/edits")
async def images_edits(request: Request):
    c = _ctx(request); ct = c["ctype"]
    if ct.startswith("multipart/form-data"):
        fields, fl = filestore.parse_multipart(ct, await request.body())
        img = fl.get("image") or fl.get("image[]")
        if not img: raise ApiError(400, "invalid_request_error", "Missing 'image' part")
        raw = img[1]; b = fields
    else:
        b = await _json(request)
        try: raw = base64.b64decode(b.get("image_base64") or b.get("image") or "", validate=True)
        except (ValueError, TypeError): raise ApiError(400, "invalid_request_error", "Invalid base64 image")
    if not raw or len(raw) > 20 * 1024 * 1024: raise ApiError(413, "request_too_large", "Image missing or larger than 20 MB")
    p = str(b.get("prompt") or "").strip()
    if not p: raise ApiError(400, "invalid_request_error", "prompt is required")
    w, h = _tamanho(b.get("size"))
    try: forca = float(b.get("strength") or 0.55)
    except ValueError: forca = 0.55
    return JSONResponse(await _img_servico("editar", {"prompt": p, "imagem_base64": base64.b64encode(raw).decode(), "largura": w, "altura": h, "forca": forca}))


@app.post("/v1/aurora/run")''')
open(S, "w").write(s); open(A, "w").write(a); print("APLICADO")
