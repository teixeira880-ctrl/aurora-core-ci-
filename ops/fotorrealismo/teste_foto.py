"""Teste do fotorrealismo a partir de um render 3D: API /v1/images/edits (como o ConstruPilot chama) e motores diretos."""
import base64, json, time, urllib.request, sys, uuid
sys.path.insert(0, "/opt/aurora/core/aurora_unified"); import keystore
IMG = open("/root/render_3d_teste.png", "rb").read()
P = ("Turn this 3D model render into a photorealistic architectural photograph. Keep exactly the same building, geometry, proportions, camera angle, "
     "number and position of windows and door, and the same materials: white rendered walls, red clay tile roof, wooden front door, grey paved driveway, lawn. "
     "Natural daylight, soft realistic shadows, real textures, high detail, sharp. No text, no watermark.")
tok, kid = keystore.create("teste-fotorrealismo", ["chat", "vision"], 30)
def guardar(nome, b64): open("/root/foto_" + nome + ".jpg", "wb").write(base64.b64decode(b64))
try:
    r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8790/v1/models", headers={"Authorization": "Bearer " + tok}), timeout=30))
    print("modelos:", [m.get("id") for m in r.get("data", [])])
    # 1) multipart, exatamente o contrato combinado com o ConstruPilot
    bd = uuid.uuid4().hex; partes = []
    for k, v in (("prompt", P), ("size", "1536x1024"), ("response_format", "b64_json")):
        partes.append(f'--{bd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    partes.append(f'--{bd}\r\nContent-Disposition: form-data; name="image"; filename="render.png"\r\nContent-Type: image/png\r\n\r\n'.encode() + IMG + b"\r\n")
    partes.append(f"--{bd}--\r\n".encode())
    t = time.time()
    rq = urllib.request.Request("http://127.0.0.1:8790/v1/images/edits", b"".join(partes), {"Content-Type": "multipart/form-data; boundary=" + bd, "Authorization": "Bearer " + tok})
    try:
        d = json.load(urllib.request.urlopen(rq, timeout=600)); guardar("api", d["data"][0]["b64_json"])
        print("API /v1/images/edits: ok em %.1f s, modelo %s" % (time.time() - t, d.get("model")))
    except urllib.error.HTTPError as e: print("API erro", e.code, e.read()[:300])
    # 2) motores diretos para comparar
    for nome, motor, forca in (("klein", "auto", 0.55), ("zimage_045", "zimage", 0.45), ("zimage_030", "zimage", 0.30)):
        t = time.time()
        rq = urllib.request.Request("http://127.0.0.1:8793/editar", json.dumps({"prompt": P, "imagem_base64": base64.b64encode(IMG).decode(), "largura": 1536, "altura": 1024, "forca": forca, "motor": motor}).encode(), {"Content-Type": "application/json"})
        try: d = json.load(urllib.request.urlopen(rq, timeout=600)); guardar(nome, d["base64"]); print(nome, "ok em %.1f s, motor %s" % (time.time() - t, d.get("motor")))
        except urllib.error.HTTPError as e: print(nome, "erro", e.code, e.read()[:300])
finally: keystore.revoke(kid)
