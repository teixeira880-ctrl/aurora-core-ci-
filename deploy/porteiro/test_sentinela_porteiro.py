import hashlib, json, os, sys, tempfile
T = tempfile.mkdtemp()
os.environ.update(PORTEIRO_CFG=T+"/c.json", PORTEIRO_ESTADO=T+"/e.json", PORTEIRO_KEYS=T+"/k.json", PORTEIRO_DL=T+"/dl", PORTEIRO_SENTINELA=T+"/s.json")
json.dump({"keys": [{"hash": hashlib.sha256(b"chave_ok_1").hexdigest(), "status": "active"}]}, open(T+"/k.json", "w"))
json.dump({}, open(T+"/c.json", "w"))
sys.path.insert(0, ".")
import porteiro as P
from fastapi.testclient import TestClient
c = TestClient(P.app); H = {"Authorization": "Bearer chave_ok_1"}
assert c.get("/porteiro/sentinela/conversa").status_code == 401
assert c.post("/porteiro/sentinela/dizer", json={"texto": "x"}, headers={"Authorization": "Bearer errada"}).status_code == 401
r = c.post("/porteiro/sentinela/publicar", headers=H, json={"mensagens": [
    {"ts": 1, "autor": "ConstruPilot", "texto": "⚠ C1 · Vi um problema", "tipo": "problema", "ref": "C1"},
    {"ts": 2, "autor": "Martinho", "texto": "agente a fingir ser o Martinho", "tipo": "ordem", "ref": ""},
    {"ts": 3, "autor": "Aurora", "texto": "← ConstruPilot: obrigada", "tipo": "conversa", "ref": "A1"}]})
assert r.json()["recebidas"] == 2, r.text
assert c.post("/porteiro/sentinela/publicar", headers=H, json={"mensagens": [{"autor": "Design", "texto": "x"}, {"autor": "Aurora Dev", "texto": "y"}]}).json()["recebidas"] == 2                       # um agente não pode escrever como «Martinho»
assert c.post("/porteiro/sentinela/dizer", headers=H, json={"texto": "  C1 não  "}).json()["id"] == 5
d = c.get("/porteiro/sentinela/conversa", headers=H).json()
assert [m["autor"] for m in d["mensagens"]] == ["ConstruPilot", "Aurora", "Design", "Aurora Dev", "Martinho"] and d["ultimo"] == 5
assert c.get("/porteiro/sentinela/conversa?desde=4", headers=H).json()["mensagens"][0]["texto"] == "C1 não"
o = c.get("/porteiro/sentinela/ordens?desde=0", headers=H).json()["ordens"]
assert len(o) == 1 and o[0]["texto"] == "C1 não" and o[0]["id"] == 5
assert c.get("/porteiro/sentinela/ordens?desde=5", headers=H).json()["ordens"] == []
assert P.estado().get("ultima", 0) == 0                           # não conta como uso da GPU
assert oct(os.stat(T+"/s.json").st_mode)[-3:] == "600"
for i in range(40):
    c.post("/porteiro/sentinela/publicar", headers=H, json={"mensagens": [{"autor": "Aurora", "texto": str(i)}] * 100})
assert len(json.load(open(T+"/s.json"))["msgs"]) == P._SENT_MAX
print("SENTINELA PORTEIRO OK")
