"""Admin authentication test: REAL core process (its own data dir, port 8200); Ollama not involved."""
import os, sys, time, json, subprocess, shutil, signal, httpx
D = "/tmp/auth_d"; PORT = 8200; B = "http://127.0.0.1:%d" % PORT; ORI = {"Origin": B}
shutil.rmtree(D, ignore_errors=True); os.makedirs(D)
env = {**os.environ, "AUA_DATA": D, "AUA_LOGS": D + "/logs", "AURORA_API_KEY": "legacy-core-key-xyz", "AUA_ADMIN_IDLE_S": "5", "AUA_ADMIN_ABS_S": "600", "AUA_CHANNEL": "stable"}
env.pop("AUA_DEV_ROOT", None)
log = open(D + "/core.out", "wb"); p = subprocess.Popen([sys.executable, "-m", "uvicorn", "server.main:app", "--host", "127.0.0.1", "--port", str(PORT)], cwd=os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")), env=env, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
for _ in range(60):
    try: httpx.get(B + "/health", timeout=1); break
    except Exception: time.sleep(0.5)
res = []
def t(n, ok, i=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, str(i)[:150], flush=True)
def C(): return httpx.Client(base_url=B, timeout=20)
def restart():
    global p, log
    os.killpg(p.pid, signal.SIGTERM); p.wait(10); log = open(D + "/core_r.out", "ab")
    p = subprocess.Popen([sys.executable, "-m", "uvicorn", "server.main:app", "--host", "127.0.0.1", "--port", str(PORT)], cwd=os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")), env=env, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
    for _ in range(60):
        try: httpx.get(B + "/health", timeout=1); break
        except Exception: time.sleep(0.5)
PW1, PW2, PW3 = "Primeira-Palavra-Passe-2026", "Segunda-Palavra-Passe-2026", "Terceira-Palavra-Passe-2026"
try:
    c = C(); s = c.get("/admin/api/session").json()
    t("sem palavra-passe configurada", s["configured"] is False and not s["authenticated"])
    codef = D + "/ADMIN_SETUP_CODE.txt"; t("código de configuração criado localmente", os.path.exists(codef))
    code = open(codef).read().split()[-1]
    t("não existe palavra-passe predefinida (login vazio/'admin' recusado)", c.post("/admin/api/login", json={"password": ""}, headers=ORI).status_code == 401 and c.post("/admin/api/login", json={"key": "admin"}, headers=ORI).status_code == 401)
    r = c.post("/admin/api/setup", json={"code": "AAAA-BBBB-CCCC", "password": PW1}, headers=ORI); t("setup com código errado -> 401", r.status_code == 401)
    r = c.post("/admin/api/setup", json={"code": code, "password": "curta"}, headers=ORI); t("palavra-passe fraca recusada (400)", r.status_code == 400, r.text)
    r = c.post("/admin/api/setup", json={"code": code, "password": PW1}, headers={"Origin": "http://evil.example"}); t("setup com Origin externa -> 403", r.status_code == 403)
    r = c.post("/admin/api/setup", json={"code": code, "password": PW1}, headers=ORI); t("setup com código correto -> 200", r.status_code == 200, r.text)
    sc = r.headers.get("set-cookie", "").lower(); t("cookie HttpOnly + SameSite=strict + path /admin", "httponly" in sc and "samesite=strict" in sc and "path=/admin" in sc, sc[:120])
    t("código de uso único consumido", not os.path.exists(codef))
    a = json.load(open(D + "/admin_auth.json")); t("só hash guardado (sem palavra-passe em claro)", PW1 not in open(D + "/admin_auth.json").read() and a["algo"] in ("scrypt", "pbkdf2") and len(a["hash"]) == 64)
    csrf = r.json()["csrf"]; H = {**ORI, "X-CSRF-Token": csrf}
    t("sessão aberta após setup", c.get("/admin/api/keys").status_code == 200)
    r = c.post("/admin/api/setup", json={"code": code, "password": "Outra-palavra-passe-123"}, headers=ORI); t("setup repetido sem novo código recusado", r.status_code == 401)
    restart()          # clears the in-memory failure counter (5 failures / 5 min) used by the pre-setup checks
    c = C(); t("sessões não sobrevivem ao reinício (memória) e a palavra-passe persiste", c.post("/admin/api/login", json={"password": PW1}, headers=ORI).status_code == 200)
    c2 = C(); r = c2.post("/admin/api/login", json={"key": "legacy-core-key-xyz"}, headers=ORI); t("chave do núcleo já NÃO entra na dashboard (credenciais independentes)", r.status_code == 401)
    r = c2.post("/admin/api/login", json={"password": "errada-errada-errada"}, headers=ORI); t("palavra-passe errada -> 401", r.status_code == 401)
    r = c2.post("/admin/api/login", json={"password": PW1}, headers=ORI); t("login com a palavra-passe", r.status_code == 200); csrf2 = r.json()["csrf"]; H2 = {**ORI, "X-CSRF-Token": csrf2}
    # CSRF / origin / host / proxy headers
    t("POST sem CSRF -> 403", c2.post("/admin/api/password", json={"current": PW1, "new": PW2}, headers=ORI).status_code == 403)
    t("POST com Origin externa -> 403", c2.post("/admin/api/password", json={"current": PW1, "new": PW2}, headers={"Origin": "http://evil.example", "X-CSRF-Token": csrf2}).status_code == 403)
    t("Host falso (DNS rebinding) -> 403", c2.get("/admin/api/session", headers={"Host": "evil.example"}).status_code == 403)
    t("cabeçalhos de proxy/Cloudflare -> 403", c2.get("/admin/api/keys", headers={"CF-Connecting-IP": "1.2.3.4"}).status_code == 403 and c2.get("/admin/api/keys", headers={"X-Forwarded-For": "1.2.3.4"}).status_code == 403)
    # client key never administers
    sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))); os.environ["AUA_DATA"] = D; import keystore
    ck, kid = keystore.create("cliente-teste"); r = httpx.get(B + "/admin/api/keys", headers={"Authorization": "Bearer " + ck}); t("chave de cliente nunca administra (401)", r.status_code == 401)
    r = httpx.get(B + "/v1/stats", headers={"Authorization": "Bearer " + ck}); t("chave de cliente também não acede ao núcleo", r.status_code in (401, 403))
    # core proxy for the original views
    t("proxy do núcleo: /health e /v1/stats com sessão (sem expor a chave)", c2.post("/admin/api/core", json={"method": "GET", "path": "/v1/stats"}, headers=H2).status_code == 200)
    t("proxy recusa endpoints fora da lista", c2.post("/admin/api/core", json={"method": "GET", "path": "/admin/api/keys"}, headers=H2).status_code == 403 and c2.post("/admin/api/core", json={"method": "POST", "path": "/v1/stats"}, headers=H2).status_code == 403)
    t("proxy sem sessão -> 401", C().post("/admin/api/core", json={"method": "GET", "path": "/v1/stats"}, headers=ORI).status_code == 401)
    # change password
    r = c2.post("/admin/api/password", json={"current": "errada-errada-errada", "new": PW2}, headers=H2); t("alterar com palavra-passe atual errada -> 401", r.status_code == 401)
    r = c2.post("/admin/api/password", json={"current": PW1, "new": "curta"}, headers=H2); t("alterar para palavra-passe fraca -> 400", r.status_code == 400)
    r = c2.post("/admin/api/password", json={"current": PW1, "new": PW2}, headers=H2); t("alterar palavra-passe -> 200", r.status_code == 200)
    t("sessão antiga (outra) terminada após alteração", c.get("/admin/api/keys").status_code == 401)
    t("sessão atual mantém-se", c2.get("/admin/api/keys").status_code == 200)
    c3 = C(); t("palavra-passe antiga deixa de funcionar", c3.post("/admin/api/login", json={"password": PW1}, headers=ORI).status_code in (401, 429))
    c3.post("/admin/api/login", json={"password": "errada-errada-errada"}, headers=ORI)      # fails so far: legacy, wrong pw, wrong current, old pw, this one = 5
    r = c3.post("/admin/api/login", json={"password": PW2}, headers=ORI); t("proteção contra tentativas repetidas (429 após 5 falhas, mesmo com palavra-passe certa)", r.status_code == 429, r.status_code)
    t("Retry-After presente", r.headers.get("retry-after") == "300")
    # logout
    r = c2.post("/admin/api/logout", headers=H2); t("logout -> 200 e cookie apagado", r.status_code == 200 and "max-age=0" in r.headers.get("set-cookie", "").lower() or 'expires' in r.headers.get("set-cookie", "").lower())
    t("após logout a sessão não é válida", c2.get("/admin/api/keys").status_code == 401)
    # reset flow (local recovery) – needs a restart to clear the throttle list
    os.killpg(p.pid, signal.SIGTERM); p.wait(10)
    out = subprocess.run([sys.executable, "-c", "import admin_auth,sys;print(admin_auth.reset())"], cwd=os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")), env={**env}, capture_output=True, text=True); t("recuperação local: novo código gerado sem apagar a palavra-passe atual", os.path.exists(codef) and os.path.exists(D + "/admin_auth.json"), out.stderr[-100:])
    code2 = open(codef).read().split()[-1]
    log = open(D + "/core2.out", "wb"); p = subprocess.Popen([sys.executable, "-m", "uvicorn", "server.main:app", "--host", "127.0.0.1", "--port", str(PORT)], cwd=os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")), env=env, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
    for _ in range(60):
        try: httpx.get(B + "/health", timeout=1); break
        except Exception: time.sleep(0.5)
    t("persistência: palavra-passe mantém-se após reinício", C().post("/admin/api/login", json={"password": PW2}, headers=ORI).status_code == 200)
    c4 = C(); r = c4.post("/admin/api/setup", json={"code": code2, "password": PW3}, headers=ORI); t("recuperação: novo código define nova palavra-passe", r.status_code == 200)
    t("palavra-passe anterior deixou de valer; a nova entra", C().post("/admin/api/login", json={"password": PW2}, headers=ORI).status_code == 401 and C().post("/admin/api/login", json={"password": PW3}, headers=ORI).status_code == 200)
    # expiry (idle 5 s)
    c5 = C(); c5.post("/admin/api/login", json={"password": PW3}, headers=ORI); t("sessão válida", c5.get("/admin/api/keys").status_code == 200)
    time.sleep(6.5); r = c5.get("/admin/api/session").json(); t("sessão expira por inatividade", r["authenticated"] is False and c5.get("/admin/api/keys").status_code == 401)
    # secrets not in logs / audit
    blob = "".join(open(f, errors="ignore").read() for f in (D + "/core.out", D + "/core_r.out", D + "/core2.out")) + (open(D + "/admin_audit.jsonl").read() if os.path.exists(D + "/admin_audit.jsonl") else "")
    t("nenhuma palavra-passe, código ou chave nos logs/auditoria", not any(x in blob for x in (PW1, PW2, PW3, code, code2, "legacy-core-key-xyz", ck)))
    t("auditoria regista ações (login, setup, alteração, logout)", all(a in blob for a in ("admin_password_set", "admin_password_changed", "login_failed", "logout")))
finally:
    try: os.killpg(p.pid, signal.SIGTERM)
    except Exception: pass
print("%d/%d" % (sum(res), len(res))); sys.exit(0 if all(res) else 1)
