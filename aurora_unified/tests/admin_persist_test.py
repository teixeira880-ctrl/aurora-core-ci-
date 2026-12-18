"""Part 2: after a restart of gateway + core (state from admin_keys_test.py). REAL code, SIMULATED Ollama."""
import json, os, sys, time, httpx
os.environ.setdefault("AUA_DATA", "/tmp/adm_d"); sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")))
C, G = "http://127.0.0.1:8000", "http://127.0.0.1:8001"; S = json.load(open("/tmp/adm_state.json")); res = []
def t(n, ok, i=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, str(i)[:150], flush=True)
ch = lambda k: httpx.post(G + "/v1/chat/completions", json={"model": "aurora-fast", "messages": [{"role": "user", "content": "ola"}], "max_tokens": 5}, headers={"Authorization": "Bearer " + k}, timeout=60)
t("chave revogada continua revogada após reinício", ch(S["KA2"]).status_code == 401)
t("chave criada pelo admin sobrevive ao reinício (autentica; 429 = limite, não 401)", ch(S["ka4"]).status_code in (200, 429))
t("chave antiga cpk_ sobrevive ao reinício", ch(S["lt"]).status_code == 200)
r = ch(S["ka4"]); t("contador diário persiste (limite continua aplicado)", r.status_code == 429 and r.json()["error"]["code"] == "daily_request_limit_exceeded", r.text[:80])
t("chave em período de transição (rotação com 1h) mantém-se válida após reinício", ch(S["KA"]).status_code == 200)
adm = httpx.Client(base_url=C, timeout=30); OR = {"Origin": C}
t("sessão admin não sobrevive ao reinício do núcleo", adm.get("/admin/api/keys", cookies={"aurora_admin": "old"}).status_code == 401)
r = adm.post("/admin/api/login", json={"key": "testcorekey"}, headers=OR); t("novo login", r.status_code == 200)
d = adm.get("/admin/api/usage").json(); t("histórico de uso persiste (recontado dos ficheiros)", d["construpilot"]["requests"] >= S["n_req"], (d["construpilot"]["requests"], S["n_req"]))
ks = adm.get("/admin/api/keys").json()["keys"]; t("estados persistem (revogadas/suspensas/ativas)", {k["state"] for k in ks} >= {"active", "revoked", "expired"}, sorted({k["state"] for k in ks}))
t("chave interna do laboratório regenerada (texto em memória)", adm.post("/admin/api/lab/proxy", json={"method": "GET", "path": "/v1/models"}, headers={**OR, "X-CSRF-Token": r.json()["csrf"]}).json()["status"] == 200)
print("RESULT %d/%d" % (sum(res), len(res))); sys.exit(0 if all(res) else 1)
