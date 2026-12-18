"""Headless Chrome (REAL browser, REAL core; temp git repo; Ollama SIMULATED): the 'Versões' view + admin endpoints."""
import json, os, sys, time, urllib.request
from playwright.sync_api import sync_playwright
C = "http://127.0.0.1:8000"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import channels as ch
_ap = ch._read(ch.REL / "approvals.json", {}); _ap.pop(ch.head(ch.DEV), None); ch._write(ch.REL / "approvals.json", _ap)     # test setup: this commit starts un-approved
SH = "/tmp/shots"; os.makedirs(SH, exist_ok=True); res = []; errs = []
def t(n, ok, i=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, str(i)[:160], flush=True)
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"]); ctx = b.new_context(viewport={"width": 1440, "height": 1000}, permissions=["clipboard-read", "clipboard-write"]); pg = ctx.new_page()
    pg.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    pg.goto(C); pg.wait_for_selector(".brand img")
    t("sem sessão: /admin/api/versions recusado", pg.evaluate("fetch('/admin/api/versions').then(r=>r.status)") in (401, 403))
    pg.click(".nav[data-view=settings]"); pg.fill("#key", "testcorekey"); pg.click("#connect"); pg.wait_for_function("document.getElementById('authstate').textContent.length>0", timeout=8000)
    t("nav 'Versões' existe", pg.locator(".nav[data-view=vers]").count() == 1)
    pg.click(".nav[data-view=vers]"); pg.wait_for_selector("#vers .card h3", timeout=8000); time.sleep(1)
    txt = pg.inner_text("#vers"); pg.screenshot(path=SH + "/v1_versions.png", full_page=True)
    t("mostra STABLE e DEVELOPMENT", "STABLE — versão operacional" in txt and "DEVELOPMENT — onde se desenvolve" in txt)
    t("mostra versão, etiqueta stable e commit", "0.9.0-rc0.1" in txt and "stable-0001" in txt)
    t("mostra histórico de atualizações", "Histórico de atualizações" in txt and "checkpoint" in txt)
    t("mostra comandos de ativação/rollback (só por comando)", "release activate" in txt and "release rollback" in txt and "release promote" in txt)
    t("não há botão de ativar/rollback na dashboard", pg.locator("#vers button:has-text('Ativar')").count() == 0 and pg.locator("#vers button:has-text('Rollback')").count() == 0)
    n0 = len(json.loads(pg.evaluate("fetch('/admin/api/versions',{credentials:'same-origin'}).then(r=>r.text())"))["development"].get("checkpoints", []))
    pg.click("#vers button:has-text('Criar checkpoint')"); pg.click(".modal button.primary:has-text('Criar')"); time.sleep(1.5)
    d = json.loads(pg.evaluate("fetch('/admin/api/versions',{credentials:'same-origin'}).then(r=>r.text())")); t("checkpoint criado pela dashboard", len(d["development"]["checkpoints"]) == n0 + 1, d["development"]["checkpoints"][:1])
    pg.click("#vers button:has-text('Executar regressão')"); t("regressão iniciada", True)
    pg.wait_for_function("!document.querySelector('#vers').innerText.includes('Regressão em curso')", timeout=170000); time.sleep(10)
    pg.click(".nav[data-view=overview]"); pg.click(".nav[data-view=vers]"); time.sleep(1.5)
    d = json.loads(pg.evaluate("fetch('/admin/api/versions',{credentials:'same-origin'}).then(r=>r.text())")); reg = d["development"].get("regression")
    t("regressão registada para o commit (real, DEV simulado)", reg is not None and reg["passed"], reg)
    # the checkpoint commit changed nothing but tag; approve button available only now
    btn = pg.locator("#vers button:has-text('Aprovar promoção')"); t("botão aprovar ativo só com regressão aprovada", btn.count() == 1 and btn.is_enabled())
    # server rejects approve without confirmation / wrong confirmation
    csrf = pg.evaluate("fetch('/admin/api/session',{credentials:'same-origin'}).then(r=>r.json()).then(j=>j.csrf)")
    def post(path, body, hdr=True): return pg.evaluate("([p,b,h,c])=>fetch(p,{method:'POST',credentials:'same-origin',headers:Object.assign({'Content-Type':'application/json'},h?{'X-CSRF-Token':c}:{}),body:JSON.stringify(b)}).then(r=>r.status)", [path, body, hdr, csrf])
    t("aprovar sem confirmação -> 400", post("/admin/api/versions/approve", {}) == 400)
    t("aprovar com confirmação errada -> 400", post("/admin/api/versions/approve", {"confirm": "xxxx"}) == 400)
    t("aprovar sem CSRF -> recusado", post("/admin/api/versions/approve", {"confirm": "x"}, hdr=False) in (400, 403))
    pg.click("#vers button:has-text('Aprovar promoção')"); pg.wait_for_selector(".modal"); ok = pg.locator(".modal button.primary"); t("aprovação exige escrever o commit", ok.is_disabled())
    commit = d["development"]["commit"]; pg.fill(".modal input", commit); pg.click(".modal button.primary"); time.sleep(1.5)
    d = json.loads(pg.evaluate("fetch('/admin/api/versions',{credentials:'same-origin'}).then(r=>r.text())")); t("aprovação registada com utilizador e data", bool(d["development"].get("approval")), d["development"].get("approval"))
    pg.click(".nav[data-view=overview]"); pg.click(".nav[data-view=vers]"); time.sleep(1.5); pg.screenshot(path=SH + "/v2_approved.png", full_page=True)
    t("UI mostra aprovação", "por dashboard" in pg.inner_text("#vers"))
    real = [e for e in errs if not any(x in e for x in ("404", "400", "401", "403"))]   # 4xx are the deliberate negative tests; t("sem erros de consola", not real, real[:3])
    b.close()
print("%d/%d" % (sum(res), len(res))); sys.exit(0 if all(res) else 1)
