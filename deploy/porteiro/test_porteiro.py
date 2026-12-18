import hashlib, json, os, sys, tempfile, threading, time, asyncio
T = tempfile.mkdtemp()
os.environ.update(PORTEIRO_CFG=T+"/c.json", PORTEIRO_ESTADO=T+"/e.json", PORTEIRO_KEYS=T+"/k.json", PORTEIRO_DL=T+"/dl")
json.dump({"keys": [{"hash": hashlib.sha256(b"chavedatuaaurora_X").hexdigest(), "status": "active"}]}, open(T+"/k.json", "w"))
json.dump({"scw_host": "127.0.0.1:18799", "scw_server": "s"}, open(T+"/c.json", "w"))
sys.path.insert(0, ".")
import porteiro as P
from fastapi import FastAPI, Request
import uvicorn
fake = FastAPI()
@fake.post("/v1/aurora/run")
async def run(r: Request): return {"answer": "olá", "auth": r.headers.get("authorization")}
@fake.get("/v1/aurora/videos/{vid}/content")
async def vmp4(vid: str):
    from fastapi import Response
    return Response(b"MP4" * 1000, media_type="video/mp4") if vid.startswith("a") else Response(b"{}", 404)
@fake.get("/health")
async def h(): return {"ok": 1}
threading.Thread(target=lambda: uvicorn.run(fake, host="127.0.0.1", port=18799, log_level="error"), daemon=True).start(); time.sleep(1.5)
P.base = lambda: "http://127.0.0.1:18799" if P.estado().get("estado") == "ligada" else None
from fastapi.testclient import TestClient
c = TestClient(P.app); H = {"Authorization": "Bearer chavedatuaaurora_X"}
assert c.post("/v1/aurora/run", json={}).status_code == 401
r = c.post("/v1/aurora/run", json={}, headers=H); assert r.status_code == 503 and r.json()["error"]["code"] == "gpu_desligada", r.text
P.mudar(estado="ligada", fornecedor="scw", ultima=0)
r = c.post("/v1/aurora/run", json={"input": "x"}, headers=H); assert r.status_code == 200 and r.json()["answer"] == "olá", r.text
assert time.time() - P.estado()["ultima"] < 5
assert c.get("/porteiro/estado", headers=H).json()["estado"] == "ligada"
r = c.post("/porteiro/segredos", json={"scw": "12345678-aaaa-bbbb-cccc-1234567890ab", "rp": "x"}, headers=H); assert r.json()["guardado"] == ["scw"], r.text
assert json.load(open(T+"/c.json"))["scw_key"].startswith("1234")
assert oct(os.stat(T+"/c.json").st_mode)[-3:] == "600"
# GPU Scaleway ligada fora do porteiro: é adotada no pedido seguinte
P.mudar(estado="desligada", fornecedor=None)
async def _run(): return "running"
async def _resp(u): return True
P.scw_estado = _run; P.responde = _resp; P._sinc = 0
import httpx; P.http = httpx.AsyncClient(timeout=30)
r = c.post("/v1/aurora/run", json={"input": "x"}, headers=H); assert r.status_code == 200, r.text
assert P.estado()["estado"] == "ligada" and P.estado()["fornecedor"] == "scw"
# transferências: imagem do telemóvel e vídeo da GPU, por um endereço que abre no navegador
import base64
assert c.post("/dl", json={"nome": "a.jpg", "b64": "AAAA"}).status_code == 401
r = c.post("/dl", json={"nome": "aurora.jpg", "b64": base64.b64encode(b"JPEGDATA").decode()}, headers=H); assert r.status_code == 200, r.text
u = r.json()["url"]; tok = u.rsplit("/", 1)[1]; assert len(tok) == 24
r = c.get("/dl/" + tok); assert r.status_code == 200 and r.content == b"JPEGDATA" and "attachment" in r.headers["content-disposition"], r.headers
assert c.get("/dl/" + "x" * 24).status_code == 404
assert c.post("/dl", json={"nome": "a.exe", "b64": "AAAA"}, headers=H).status_code == 400
assert c.post("/dl", json={"nome": "a.jpg", "b64": "%%%"}, headers=H).status_code == 400
json.dump({**json.load(open(T+"/c.json")), "dl_host": "1-2-3-4.sslip.io"}, open(T+"/c.json", "w"))
r = c.post("/dl", json={"video": "a" * 32}, headers=H); assert r.json()["url"] == "https://1-2-3-4.sslip.io/dl/video/" + "a" * 32, r.text
assert c.post("/dl", json={"video": "../x"}, headers=H).status_code == 400
r = c.get("/dl/video/" + "a" * 32); assert r.status_code == 200 and r.content == b"MP4" * 1000 and "attachment" in r.headers["content-disposition"], r.text
assert c.get("/dl/video/" + "b" * 32).status_code == 404
print("OK porteiro")
