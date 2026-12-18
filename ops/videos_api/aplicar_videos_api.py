"""API de vídeos no formato OpenAI para a ConstruPilot + embeddings tolerantes a nomes OpenAI. Idempotente.
POST /v1/videos {prompt, seconds?, size?, image_base64?|input_reference (multipart)} -> {id:"video_<hex>", status, progress…}
GET  /v1/videos/{id} -> estado (queued|in_progress|completed|failed); GET /v1/videos/{id}/content -> MP4 (com chave).
/v1/embeddings: «text-embedding-*» passa a usar aurora-embed-m3 (antes 404); outros nomes desconhecidos continuam 404."""
import sys, pathlib
a = pathlib.Path(sys.argv[1]) / "app.py"; t = a.read_text(encoding="utf-8")
if '"/v1/videos"' in t: print("app.py já tinha"); sys.exit(0)
pares = [
 ('("POST", "/v1/aurora/run"): "orchestrate",', '("POST", "/v1/aurora/run"): "orchestrate", ("POST", "/v1/videos"): "orchestrate",'),
 ('       (re.compile(r"^/v1/aurora/videos/[0-9a-f]{32}$"), ("GET",), "orchestrate")]',
  '       (re.compile(r"^/v1/aurora/videos/[0-9a-f]{32}$"), ("GET",), "orchestrate"),\n       (re.compile(r"^/v1/videos/video_[0-9a-f]{32}(/content)?$"), ("GET",), "orchestrate")]'),
 ('    if b.get("model") not in (None, "aurora-embed-m3"): raise ApiError(404, "model_not_found", "Model not found: use aurora-embed-m3")',
  '    if b.get("model") not in (None, "aurora-embed-m3") and not str(b.get("model")).startswith("text-embedding"): raise ApiError(404, "model_not_found", "Model not found: use aurora-embed-m3")'),
]
for x, y in pares:
    if t.count(x) != 1: sys.exit("FALHA: %d x %r" % (t.count(x), x[:70]))
    t = t.replace(x, y)
t = t.rstrip("\n") + '''


# ---------------------------------------------------------------- vídeos (formato OpenAI /v1/videos; motor local Wan 2.2)
_VEST = {"fila": "queued", "a_gerar": "in_progress", "pronto": "completed", "erro": "failed"}


def _video_obj(vid, d, extra=None):
    st = _VEST.get(d.get("estado"), "queued")
    o = {"id": "video_" + vid, "object": "video", "model": "aurora-video", "status": st, "progress": int(round(100 * float(d.get("progresso") or (1 if st == "completed" else 0)))),
         "created_at": int(d.get("criado") or time.time()), **(extra or {})}
    if st == "failed": o["error"] = {"code": "video_generation_failed", "message": str(d.get("erro") or "falhou")[:200]}
    return o


@app.post("/v1/videos")
async def videos_create(request: Request):
    c = _ctx(request); ct = c["ctype"]; img = None
    if ct.startswith("multipart/form-data"):
        b, fl = filestore.parse_multipart(ct, await request.body())
        ref = fl.get("input_reference")
        if ref: img = base64.b64encode(ref[1]).decode()
    else:
        b = await _json(request); img = b.get("image_base64") or None
    p = str(b.get("prompt") or "").strip()
    if not p: raise ApiError(400, "invalid_request_error", "prompt is required")
    try: seg = max(4, min(int(float(b.get("seconds") or 5)), 60))
    except (TypeError, ValueError): raise ApiError(400, "invalid_request_error", "seconds must be a number")
    w, h = _tamanho(b.get("size") or "1280x720")
    formato = "quadrado" if not w or w == h else ("paisagem" if w > h else "retrato")
    corpo = {"prompt": p[:1500], "segundos": seg, "formato": formato, **({"imagem_b64": img} if img else {})}
    try: r = await asyncio.to_thread(extras._vidgen_sync, corpo)
    except Exception: raise ApiError(503, "engine_unavailable", "Video engine unavailable", {"Retry-After": "60"})
    if not r.get("id"): raise ApiError(502, "engine_unavailable", "Video engine: " + str(r.get("erro") or "erro")[:160])
    return _video_obj(r["id"], {"estado": "fila"}, {"seconds": str(seg), "size": "%sx%s" % (w or 960, h or 960), "estimated_seconds": r.get("estimativa_s")})


def _vid_id(video_id):
    if not video_id.startswith("video_") or not _VID.match(video_id[6:]): raise ApiError(404, "not_found", "Unknown video")
    return video_id[6:]


@app.get("/v1/videos/{video_id}")
async def videos_get(video_id: str, request: Request):
    _ctx(request); vid = _vid_id(video_id)
    code, d = await asyncio.to_thread(extras.video_estado_sync, vid)
    if code == 404: raise ApiError(404, "not_found", "Unknown video")
    return _video_obj(vid, d)


@app.get("/v1/videos/{video_id}/content")
async def videos_content(video_id: str, request: Request):
    _ctx(request); vid = _vid_id(video_id)
    try: raw = await asyncio.to_thread(extras.video_mp4_sync, vid)
    except Exception: raise ApiError(404, "not_found", "Video not ready")
    return Response(raw, media_type="video/mp4", headers={"Content-Disposition": 'attachment; filename="%s.mp4"' % video_id})
'''
a.write_text(t, encoding="utf-8"); print("app.py corrigido (videos + embeddings)")
