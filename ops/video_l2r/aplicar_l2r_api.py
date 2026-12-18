"""/v1/videos passa a aceitar o modelo aurora-arch-l2r (vídeo fotorrealista a partir do layout 3D; serviço 127.0.0.1:8795).
POST /v1/videos multipart: model=aurora-arch-l2r, prompt, layout_video (mp4), first_frame ou input_reference (opcional), size.
GET /v1/videos/{id} e /content procuram primeiro no serviço L2R e depois no serviço de vídeo antigo. Idempotente."""
import re, sys, pathlib
a = pathlib.Path(sys.argv[1]) / "app.py"; t = a.read_text(encoding="utf-8")
if "_l2r_sync" in t: print("já aplicado"); sys.exit(0)
def tr(x, y):
    global t
    if t.count(x) != 1: sys.exit("FALHA: %d x %r" % (t.count(x), x[:70]))
    t = t.replace(x, y)
# uploads grandes também em /v1/videos (o mp4 do layout)
m = re.search(r'^UPLOAD = \{[^\n]*\}$', t, re.M)
if not m: sys.exit("FALHA: linha UPLOAD")
if '"/v1/videos"' not in m.group(0): t = t.replace(m.group(0), m.group(0)[:-1] + ', "/v1/videos"}')
tr('''    c = _ctx(request); ct = c["ctype"]; img = None
    if ct.startswith("multipart/form-data"):
        b, fl = filestore.parse_multipart(ct, await request.body())
        ref = fl.get("input_reference")
        if ref: img = base64.b64encode(ref[1]).decode()
    else:
        b = await _json(request); img = b.get("image_base64") or None''',
'''    c = _ctx(request); ct = c["ctype"]; img = None; fl = {}
    if ct.startswith("multipart/form-data"):
        b, fl = filestore.parse_multipart(ct, await request.body())
        ref = fl.get("input_reference")
        if ref: img = base64.b64encode(ref[1]).decode()
    else:
        b = await _json(request); img = b.get("image_base64") or None
    if fl.get("layout_video") or b.get("layout_video_base64") or str(b.get("model") or "") == "aurora-arch-l2r":
        return await _videos_l2r(b, fl, img)''')
t = t.rstrip("\n") + '''


# ---------------------------------------------------------------- vídeo fotorrealista a partir do layout 3D (LTX-2.5 + Layout to Render)
L2R = "http://127.0.0.1:8795"


def _l2r_sync(metodo, rota, corpo=None, timeout=60):
    import urllib.request, urllib.error
    rq = urllib.request.Request(L2R + rota, data=None if corpo is None else json.dumps(corpo).encode(), headers={"Content-Type": "application/json"}, method=metodo)
    try:
        with urllib.request.urlopen(rq, timeout=timeout) as r: return r.status, r.read(), r.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e: return e.code, e.read(), ""


async def _videos_l2r(b, fl, img):
    p = str(b.get("prompt") or "").strip()
    if not p: raise ApiError(400, "invalid_request_error", "prompt is required")
    if fl.get("layout_video"): lay = base64.b64encode(fl["layout_video"][1]).decode()
    elif b.get("layout_video_base64"): lay = str(b["layout_video_base64"])
    else: raise ApiError(400, "invalid_request_error", "layout_video (mp4 from the 3D editor) is required for aurora-arch-l2r")
    f0 = fl.get("first_frame")
    f0 = base64.b64encode(f0[1]).decode() if f0 else (b.get("first_frame_base64") or img)
    w, h = _tamanho(b.get("size") or "1280x704")
    formato = "quadrado" if not w or w == h else ("paisagem" if w > h else "retrato")
    corpo = {"prompt": p[:1500], "layout_b64": lay, "formato": formato, **({"frame0_b64": f0} if f0 else {}), **({"seed": int(b["seed"])} if str(b.get("seed") or "").isdigit() else {})}
    try: code, raw, _ = await asyncio.to_thread(_l2r_sync, "POST", "/gerar", corpo, 120)
    except Exception: raise ApiError(503, "engine_unavailable", "Layout-to-render engine unavailable", {"Retry-After": "60"})
    try: r = json.loads(raw)
    except ValueError: r = {}
    if code != 200 or not r.get("id"): raise ApiError(503 if code == 503 else 502, "engine_unavailable", "Layout-to-render: " + str(r.get("erro") or code)[:160])
    tam = {"paisagem": "1280x704", "retrato": "704x1280", "quadrado": "960x960"}[formato]
    return _video_obj(r["id"], {"estado": "fila"}, {"model": "aurora-arch-l2r", "seconds": "5", "size": tam, "estimated_seconds": r.get("estimativa_s")})
'''
tr('''    _ctx(request); vid = _vid_id(video_id)
    code, d = await asyncio.to_thread(extras.video_estado_sync, vid)
    if code == 404: raise ApiError(404, "not_found", "Unknown video")
    return _video_obj(vid, d)''',
'''    _ctx(request); vid = _vid_id(video_id)
    try:
        c2, raw, _ = await asyncio.to_thread(_l2r_sync, "GET", "/estado/" + vid, None, 20)
        if c2 == 200: return _video_obj(vid, json.loads(raw), {"model": "aurora-arch-l2r"})
    except Exception: pass
    code, d = await asyncio.to_thread(extras.video_estado_sync, vid)
    if code == 404: raise ApiError(404, "not_found", "Unknown video")
    return _video_obj(vid, d)''')
tr('''    _ctx(request); vid = _vid_id(video_id)
    try: raw = await asyncio.to_thread(extras.video_mp4_sync, vid)''',
'''    _ctx(request); vid = _vid_id(video_id)
    try:
        c2, raw2, ct2 = await asyncio.to_thread(_l2r_sync, "GET", "/video/" + vid, None, 120)
        if c2 == 200 and ct2.startswith("video/"):
            return Response(raw2, media_type="video/mp4", headers={"Content-Disposition": 'attachment; filename="%s.mp4"' % video_id})
    except Exception: pass
    try: raw = await asyncio.to_thread(extras.video_mp4_sync, vid)''')
a.write_text(t, encoding="utf-8"); print("APLICADO")
