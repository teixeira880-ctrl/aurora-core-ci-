"""Modelos 3D grandes deixam de vir dentro da resposta JSON (base64 de ~13 MB rebentava a ponte do Android).
O GLB fica guardado 24 h com um id aleatório de 128 bits e a app abre-o por URL, como os vídeos."""
import sys
U = "/opt/aurora/core/aurora_unified/"
e = open(U + "extras.py").read(); a = open(U + "app.py").read()
if "modelos3d" in e: print("JA_APLICADO"); sys.exit(0)
old = '''                   model3d={"formato": "glb", "bytes": len(glb), "sha256": hashlib.sha256(glb).hexdigest(), "glb_base64": base64.b64encode(glb).decode()})'''
assert e.count(old) == 1, "extras: padrão model3d"
e = e.replace(old, '''                   model3d=_glb_guardar(glb))


DIR3D = "/var/lib/aurora/data/modelos3d"
def _glb_guardar(glb):
    """GLB até 1,5 MB segue em base64; maior fica 24 h no disco e a app abre-o por /v1/aurora/modelos3d/<id>/content."""
    import secrets
    m = {"formato": "glb", "bytes": len(glb), "sha256": hashlib.sha256(glb).hexdigest()}
    try:
        os.makedirs(DIR3D, exist_ok=True); agora = time.time()
        for f in os.listdir(DIR3D):
            p = os.path.join(DIR3D, f)
            if agora - os.path.getmtime(p) > 86400: os.remove(p)
        i = secrets.token_hex(16)
        with open(os.path.join(DIR3D, i + ".glb"), "wb") as f: f.write(glb)
        m["id"] = i
    except Exception:
        pass
    if len(glb) <= 1_500_000 or "id" not in m: m["glb_base64"] = base64.b64encode(glb).decode()
    return m


def modelo3d_sync(i):
    with open(os.path.join(DIR3D, i + ".glb"), "rb") as f: return f.read()''')
o1 = '''_VIDEO_MP4 = re.compile(r"^/v1/aurora/videos/[0-9a-f]{32}/content$")'''
assert a.count(o1) == 1, "app: _VIDEO_MP4"
a = a.replace(o1, '''_VIDEO_MP4 = re.compile(r"^/v1/aurora/(videos|modelos3d)/[0-9a-f]{32}/content$")''')
o2 = '''@app.delete("/v1/files/{fid}")'''
assert a.count(o2) == 1, "app: delete files"
a = a.replace(o2, '''@app.get("/v1/aurora/modelos3d/{mid}/content")
async def modelo3d_glb(mid: str, request: Request):
    """Sem chave: o id (128 bits aleatórios, válido 24 h) é o próprio acesso, para o visualizador 3D da app o abrir."""
    if not _VID.match(mid): raise ApiError(404, "not_found", "Unknown model")
    try: raw = await asyncio.to_thread(extras.modelo3d_sync, mid)
    except Exception: raise ApiError(404, "not_found", "Model not found")
    return Response(raw, media_type="model/gltf-binary", headers={"Content-Disposition": 'inline; filename="aurora-3d-%s.glb"' % mid[:8], "Cache-Control": "private, max-age=86400", "Access-Control-Allow-Origin": "*"})


''' + o2)
open(U + "extras.py", "w").write(e); open(U + "app.py", "w").write(a); print("APLICADO")
