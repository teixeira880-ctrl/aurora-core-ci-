"""Admin/keys test. REAL: core (admin_api), gateway (enforcement), keystore, usage ledger, files, tasks, control channel.
SIMULATED: Ollama (stub2.py). Run against the container stack (stack.sh) with AUA_DATA=/tmp/adm_d."""
import base64, concurrent.futures as cf, json, os, subprocess, sys, threading, time
import httpx
os.environ.setdefault("AUA_DATA", "/tmp/adm_d"); sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))); import keystore
C, G = "http://127.0.0.1:8000", "http://127.0.0.1:8001"; OR = {"Origin": C}
DATA = os.environ["AUA_DATA"]; res = []
def t(n, ok, i=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, str(i)[:150], flush=True)
def chat(tok, content="ola", model="aurora-fast", mt=5, **kw): return httpx.post(G + "/v1/chat/completions", json={"model": model, "messages": [{"role": "user", "content": content}], "max_tokens": mt}, headers={"Authorization": "Bearer " + tok}, timeout=kw.pop("timeout", 60))
def code(r):
    try: return (r.json().get("error") or {}).get("code")
    except ValueError: return None
adm = httpx.Client(base_url=C, timeout=60)
# ---------- admin protection
t("admin sem sessão -> 401", adm.get("/admin/api/keys").status_code == 401)
t("login sem Origin -> 403", adm.post("/admin/api/login", json={"key": "testcorekey"}).status_code == 403)
t("login com Origin externo -> 403", adm.post("/admin/api/login", json={"key": "testcorekey"}, headers={"Origin": "https://evil.example"}).status_code == 403)
t("login com chave errada -> 401", adm.post("/admin/api/login", json={"key": "x"}, headers=OR).status_code == 401)
t("login com chave de cliente -> 401", adm.post("/admin/api/login", json={"key": keystore.create("tmp-login")[0]}, headers=OR).status_code == 401)
r = adm.post("/admin/api/login", json={"key": "testcorekey"}, headers=OR); t("login administrativo", r.status_code == 200 and r.json()["csrf"])
CS = {**OR, "X-CSRF-Token": r.json()["csrf"]}
sc = r.headers.get("set-cookie", "").lower(); t("cookie HttpOnly + SameSite=Strict + Path=/admin", "httponly" in sc and "samesite=strict" in sc and "path=/admin" in sc)
t("pedido de leitura autenticado 200", adm.get("/admin/api/keys").status_code == 200)
for h, n in (({"CF-Connecting-IP": "1.2.3.4"}, "cf-connecting-ip"), ({"X-Forwarded-For": "1.2.3.4"}, "x-forwarded-for"), ({"CF-Ray": "abc"}, "cf-ray")):
    t("via proxy/túnel (%s) -> 403" % n, adm.get("/admin/api/keys", headers=h).status_code == 403)
t("Host externo -> 403", adm.get("/admin/api/keys", headers={"Host": "aurora.trycloudflare.com"}).status_code == 403)
t("POST sem CSRF -> 403", adm.post("/admin/api/keys", json={"name": "x"}, headers=OR).status_code == 403)
t("POST com CSRF errado -> 403", adm.post("/admin/api/keys", json={"name": "x"}, headers={**OR, "X-CSRF-Token": "bad"}).status_code == 403)
t("POST com Origin externo -> 403", adm.post("/admin/api/keys", json={"name": "x"}, headers={"Origin": "https://evil.example", "X-CSRF-Token": CS["X-CSRF-Token"]}).status_code == 403)
def A(m, p, b=None, **k): return adm.request(m, "/admin/api" + p, json=b, headers=CS if m != "GET" else {}, **k)
# ---------- create
r = A("POST", "/keys", {"name": "teste-a", "client": "Cliente A", "description": "d", "scopes": ["chat", "calc", "embeddings", "orchestrate", "files"], "models": ["aurora-fast"],
                         "rate_chat": 30, "daily_requests": 1000, "daily_tokens": 100000, "monthly_tokens": 1000000, "max_conc": 2, "delegate_tenants": True})
d = r.json(); KA, IA = d.get("key", ""), d.get("id")
t("criar chave: 200 + prefixo chavedatuaaurora_", r.status_code == 200 and KA.startswith("chavedatuaaurora_"), KA[:22])
t("entropia >= 256 bits (>=43 chars base64url)", len(KA) - len("chavedatuaaurora_") >= 43, len(KA))
t("aviso de exibição única + configuração com a chave", "não voltará" in d["notice"] and KA in d["integration"] and "chavedatuaaurora_" in d["integration"])
kj = open(DATA + "/keys.json", encoding="utf-8").read(); t("keys.json: só hash + metadados (chave completa ausente)", KA not in kj and keystore._hash(KA) in kj)
t("listagem/detalhe sem chave nem hash", KA not in adm.get("/admin/api/keys").text and "\"hash\"" not in adm.get("/admin/api/keys").text and "\"hash\"" not in adm.get("/admin/api/keys/" + IA).text)
t("integração posterior usa marcador", "<CHAVE_API>" in adm.get("/admin/api/keys/%s/integration" % IA).json()["text"] and KA not in adm.get("/admin/api/keys/%s/integration" % IA).text)
t("autenticação com chave nova", httpx.get(G + "/v1/models", headers={"Authorization": "Bearer " + KA}).status_code == 200)
t("prefixo desconhecido -> 401", httpx.get(G + "/v1/models", headers={"Authorization": "Bearer xxx_" + KA[17:]}).status_code == 401)
r = chat(KA); t("chat com chave nova + tokens medidos", r.status_code == 200 and r.json()["usage"]["total_tokens"] > 0)
# ---------- legacy
lt = "cpk_" + "L" * 43; e = keystore._new_record(lt, "construpilot", scopes=["chat", "calc", "embeddings", "orchestrate"])
with keystore._locked(): dd = keystore._load(); dd["keys"].append(e); keystore._save(dd)
t("chave antiga cpk_ continua a autenticar", chat(lt).status_code == 200)
ks = adm.get("/admin/api/keys").json()["keys"]; t("cpk_ listada, sem hash, marcada ConstruPilot", any(k["id"] == e["id"] and k["construpilot"] for k in ks))
# ---------- permissions edit
t("edição: remover 'chat' -> efeito imediato", A("PATCH", "/keys/" + IA, {"scopes": ["calc", "embeddings", "files"]}).status_code == 200 and chat(KA).status_code == 403 and code(chat(KA)) == "permission_denied")
A("PATCH", "/keys/" + IA, {"scopes": ["chat", "calc", "embeddings", "orchestrate", "files"]}); t("edição: repor 'chat' -> 200", chat(KA).status_code == 200)
t("modelo não autorizado -> 403 model_not_allowed", code(chat(KA, model="aurora-pro")) == "model_not_allowed")
A("PATCH", "/keys/" + IA, {"name": "teste-a2", "client": "Cliente A2", "description": "novo"}); t("edição de nome/cliente/descrição", adm.get("/admin/api/keys/" + IA).json()["label"] == "teste-a2")
A("PATCH", "/keys/" + IA, {"engines": ["chat"]})
r = httpx.post(G + "/v1/calculations", json={"operation": "concrete_volume", "inputs": {"area_m2": 10, "thickness_cm": 10}}, headers={"Authorization": "Bearer " + KA}); t("motor não autorizado (concrete) -> 403 engine_not_allowed", code(r) == "engine_not_allowed")
A("PATCH", "/keys/" + IA, {"engines": []}); t("sem restrição de motores -> cálculo 200", httpx.post(G + "/v1/calculations", json={"operation": "concrete_volume", "inputs": {"area_m2": 10, "thickness_cm": 10}}, headers={"Authorization": "Bearer " + KA}).status_code == 200)
# ---------- suspend / reactivate / revoke
A("POST", "/keys/%s/suspend" % IA, {}); r = chat(KA); t("suspensa: 403 key_suspended imediato (sem reinício)", r.status_code == 403 and code(r) == "key_suspended")
t("estado 'suspended' na listagem", adm.get("/admin/api/keys/" + IA).json()["state"] == "suspended")
t("editar chave suspensa permitido", A("PATCH", "/keys/" + IA, {"rate_chat": 25}).status_code == 200)
A("POST", "/keys/%s/reactivate" % IA, {}); t("reativada: 200", chat(KA).status_code == 200)
t("revogar sem confirmação -> 400", A("POST", "/keys/%s/revoke" % IA, {}).status_code == 400)
# ---------- rotation (before revoke)
r = A("POST", "/keys/%s/rotate" % IA, {"confirm": IA, "grace_seconds": 3600}); d2 = r.json(); KA2, IA2 = d2.get("key", ""), d2.get("id")
t("rotação com transição: nova chave + antiga válida", r.status_code == 200 and KA2.startswith("chavedatuaaurora_") and chat(KA).status_code == 200 and chat(KA2).status_code == 200)
t("nova chave herda configuração", d2["entry"]["scopes"] == adm.get("/admin/api/keys/" + IA).json()["scopes"] and d2["entry"]["daily_tokens"] == 100000 and d2["entry"]["client"] == "Cliente A2")
t("antiga fica com validade (transição) e ligação rotated_to", adm.get("/admin/api/keys/" + IA).json()["expires_at"] and adm.get("/admin/api/keys/" + IA).json()["rotated_to"] == IA2)
r = A("POST", "/keys/%s/rotate" % IA2, {"confirm": IA2, "grace_seconds": 0}); KA3, IA3 = r.json()["key"], r.json()["id"]; t("rotação imediata: antiga 401", chat(KA2).status_code == 401 and chat(KA3).status_code == 200)
r = A("POST", "/keys/%s/revoke" % IA3, {"confirm": IA3}); t("revogar com confirmação -> 200 e 401 imediato", r.status_code == 200 and chat(KA3).status_code == 401)
t("revogada não reativa", A("POST", "/keys/%s/reactivate" % IA3, {}).status_code == 400)
t("revogada não editável", A("PATCH", "/keys/" + IA3, {"rate_chat": 5}).status_code == 400)
t("revogada não rotável", A("POST", "/keys/%s/rotate" % IA3, {"confirm": IA3}).status_code == 400)
t("histórico de eventos", {"created", "revoked"} <= {x["type"] for x in adm.get("/admin/api/keys/" + IA3).json()["events"]} or {"created", "rotated"} <= {x["type"] for x in adm.get("/admin/api/keys/" + IA2).json()["events"]})
# ---------- expiration
r = A("POST", "/keys", {"name": "exp", "expires_at": int(time.time()) + 3, "scopes": ["chat"]}); KE = r.json()["key"]
t("expiração: válida antes", chat(KE).status_code == 200); time.sleep(3.5); r = chat(KE); t("expiração: 401 após a data", r.status_code == 401 and "expired" in r.text)
t("data de expiração no passado rejeitada", A("POST", "/keys", {"name": "x", "expires_at": int(time.time()) - 5}).status_code == 400)
# ---------- limits
def mk(**o): r = A("POST", "/keys", {"name": "lim", "scopes": ["chat", "files", "orchestrate"], **o}); return r.json()["key"], r.json()["id"]
k, i = mk(rate_chat=2); codes = [chat(k).status_code for _ in range(3)]; t("limite pedidos/min", codes == [200, 200, 429], codes)
k, i = mk(daily_requests=2); codes = [chat(k).status_code for _ in range(3)]; r = chat(k); t("limite pedidos/dia", codes == [200, 200, 429] and code(r) == "daily_request_limit_exceeded" and r.headers.get("retry-after"), codes)
k, i = mk(daily_tokens=5); a1 = chat(k).status_code; r = chat(k); t("limite tokens/dia (após consumo)", a1 == 200 and r.status_code == 429 and code(r) == "daily_token_limit_exceeded", code(r))
k, i = mk(monthly_tokens=5); a1 = chat(k).status_code; r = chat(k); t("limite tokens/mês", a1 == 200 and r.status_code == 429 and code(r) == "monthly_token_limit_exceeded", code(r))
k, i = mk(max_conc=1, rate_chat=60)
with cf.ThreadPoolExecutor(4) as ex: sts = sorted(f.result().status_code for f in [ex.submit(chat, k, "x") for _ in range(4)])
t("limite de concorrência", 429 in sts and 200 in sts, sts)
# ---------- tenant isolation
r = httpx.post(G + "/v1/files", files={"file": ("a.csv", b"x,y\n1,2\n", "text/csv")}, headers={"Authorization": "Bearer " + KA, "X-Aurora-Tenant": "t1"}); fid = r.json().get("id")
t("tenant: upload na partição t1", r.status_code == 200 and fid, r.text[:80])
t("tenant: outra partição -> 404", httpx.get(G + "/v1/files/" + fid, headers={"Authorization": "Bearer " + KA, "X-Aurora-Tenant": "t2"}).status_code == 404)
kb, ib = mk(); A("PATCH", "/keys/" + ib, {"scopes": ["chat", "files"]})
t("tenant: outra chave -> 404", httpx.get(G + "/v1/files/" + fid, headers={"Authorization": "Bearer " + kb}).status_code == 404)
t("tenant: mesma chave/partição lê", httpx.get(G + "/v1/files/" + fid, headers={"Authorization": "Bearer " + KA, "X-Aurora-Tenant": "t1"}).status_code == 200)
t("tenant sem delegação -> 400", httpx.get(G + "/v1/files", headers={"Authorization": "Bearer " + kb, "X-Aurora-Tenant": "t1"}).status_code == 400)
# ---------- task cancellation from the dashboard
kc, ic = mk(max_conc=3, rate_chat=60)
H = {"Authorization": "Bearer " + kc}
tid = httpx.post(G + "/v1/tasks", json={"type": "chat", "input": {"model": "aurora-fast", "messages": [{"role": "user", "content": "SLOWFOREVER"}]}}, headers=H).json()["id"]
box = {}; th = threading.Thread(target=lambda: box.update(r=chat(kc, "SLOWFOREVER", timeout=40))); th.start(); time.sleep(2)
det = adm.get("/admin/api/keys/" + ic).json(); t("monitorização: tarefas em execução da chave", det["running"] >= 1, det["running"])
r = A("POST", "/keys/%s/cancel-tasks" % ic, {"confirm": ic}); t("cancelar tarefas da chave (canal de controlo)", r.status_code == 200 and (r.json().get("cancelled") or 0) >= 1, r.json())
th.join(10); st = httpx.get(G + "/v1/tasks/" + tid, headers=H).json()["status"]
t("tarefa cancelada efetivamente", st == "cancelled", st); t("pedido em curso terminou com 409 request_cancelled", box.get("r") is not None and box["r"].status_code == 409 and code(box["r"]) == "request_cancelled", box.get("r") and box["r"].status_code)
t("cancelar não afeta outras chaves", chat(KA).status_code == 200)
t("cancelar exige confirmação", A("POST", "/keys/%s/cancel-tasks" % ic, {}).status_code == 400)
# ---------- admin endpoints unreachable via gateway / client key
for p in ("/admin/api/keys", "/admin/api/login", "/admin", "/", "/v1/system", "/v1/engines", "/v1/guardian/status"):
    r = httpx.get(G + p, headers={"Authorization": "Bearer " + KA}); t("gateway+chave normal: %s não acessível (%s)" % (p, r.status_code), r.status_code in (401, 403, 404))
t("gateway sem chave: /admin/api/keys -> 401", httpx.get(G + "/admin/api/keys").status_code == 401)
t("core: chave de cliente nunca abre /admin", httpx.get(C + "/admin/api/keys", headers={"Authorization": "Bearer " + KA}).status_code in (401, 403))
# ---------- monitoring endpoints (real data)
for p in ("overview", "resources", "models", "engines", "guardian", "tunnel", "benchmarks", "usage", "requests", "meta"):
    r = adm.get("/admin/api/" + p); t("endpoint /%s 200" % p, r.status_code == 200, r.text[:60])
ov = adm.get("/admin/api/overview").json(); t("overview: gateway vivo, versão, aplica limites", ov["gateway"]["up"] and ov["gateway"]["enforces_limits"] and ov["official_version"] == open(os.path.join(os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")), "VERSION")).read().strip() and ov["today"]["requests"] > 0)
t("tunnel: sem cloudflared não inventa endereço", adm.get("/admin/api/tunnel").json()["external_url"] is None and adm.get("/admin/api/tunnel").json()["running"] is False)
us = adm.get("/admin/api/usage").json(); cl = {c["client"]: c for c in us["by_client"]}
t("uso por cliente com tokens reais", cl["Cliente A2"]["tokens_in"] + cl["Cliente A2"]["tokens_out"] > 0 and us["construpilot"]["found"] and us["construpilot"]["requests"] >= 1, cl.get("Cliente A2"))
fd = adm.get("/admin/api/requests?limit=50").json()["items"]; t("pedidos em tempo real (sem conteúdo)", len(fd) > 5 and all(set(x) <= {"t", "key", "client", "method", "path", "status", "ms", "model", "engines", "tokens_in", "tokens_out", "rejected", "internal"} for x in fd))
t("pedidos rejeitados identificados", any(x["rejected"] for x in fd))
r = adm.post("/admin/api/lab/proxy", json={"method": "POST", "path": "/v1/chat/completions", "body": {"model": "aurora-fast", "messages": [{"role": "user", "content": "ola"}], "max_tokens": 5}}, headers=CS)
t("laboratório: chat real via gateway", r.status_code == 200 and r.json()["status"] == 200 and "choices" in r.json()["body"])
r = adm.post("/admin/api/lab/proxy", json={"method": "POST", "path": "/v1/calculations", "body": {"operation": "concrete_volume", "inputs": {"area_m2": 100, "thickness_cm": 10}}}, headers=CS)
t("laboratório: cálculo determinístico", r.json()["status"] == 200 and r.json()["body"]["result"], str(r.json()["body"])[:80])
t("laboratório: endpoint fora da lista -> 400", adm.post("/admin/api/lab/proxy", json={"method": "GET", "path": "/v1/files"}, headers=CS).status_code == 400)
# ---------- logs hygiene
blob = ""
for root, _, fs in os.walk(DATA):
    for f in fs:
        if f.endswith((".jsonl", ".json", ".log")) and f != "keys.json": blob += open(os.path.join(root, f), encoding="utf-8", errors="ignore").read()
for f in os.listdir("/tmp/adm_l"): blob += open("/tmp/adm_l/" + f, encoding="utf-8", errors="ignore").read()
t("logs/uso/auditoria: sem chaves completas", not any(x in blob for x in (KA, KA2, KA3, "L" * 43)))
t("logs/uso: sem prompts (SLOWFOREVER/ola)", "SLOWFOREVER" not in blob and '"content"' not in blob)
# ---------- persistence after restart
snap = adm.get("/admin/api/keys/" + IA2).json()
ka4, ia4 = mk(daily_requests=1); chat(ka4)
open("/tmp/adm_state.json", "w").write(json.dumps({"KA2": KA2, "IA2": IA2, "ka4": ka4, "ia4": ia4, "KA": KA, "lt": lt, "n_req": adm.get("/admin/api/usage").json()["construpilot"]["requests"]}))
print("RESULT %d/%d" % (sum(res), len(res)), "FAILED" if not all(res) else "OK"); sys.exit(0 if all(res) else 1)
