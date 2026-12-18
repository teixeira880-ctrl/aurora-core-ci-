"""Headless Chrome against the REAL supervisor (Linux; simulated Ollama): Control Center, Cloudflare, Backups, Logs, Settings, Clients, Models, Engines."""
import os, sys, time, json, subprocess, httpx
from playwright.sync_api import sync_playwright
os.environ.update(AUA_ROOT=os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")), AUA_DATA="/tmp/sv_d", AUA_LOGS="/tmp/sv_l", AUA_SECRET_BACKEND="testfile", AUA_SECRET_DIR="/tmp/sv_sec", AUA_SV_VENV_PY=sys.executable, AUA_SV_VISION_PY=sys.executable,
                  FAKE_OLLAMA_PORT="21434", AUA_TUNNEL_SCHEME="http", FAKE_CF_HOST="127.0.0.1:18001", AUA_RC_DIR="/mnt/user-data/uploads/AuroraAPI/experimental/rc575", AUA_ENGINES_DIR=os.path.join(os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")), "engines"), PYTHONPATH=os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")))
D, L, B, SH = "/tmp/sv_d", "/tmp/sv_l", "http://127.0.0.1:18090", "/tmp/shots"; os.makedirs(SH, exist_ok=True); ORI = {"Origin": B}
def kill_all():
    for pat in ("supervisor.service", "uvicorn server.main", "run_gateway.py", "worker.py", "fake_ollama.py", "fake_cf.py"): subprocess.run(["pkill", "-9", "-f", pat])
    time.sleep(1)
kill_all(); subprocess.run(["rm", "-rf", D, L, "/tmp/sv_sec"]); os.makedirs(D); os.makedirs(L)
json.dump({"ports": {"dashboard": 18090, "core": 18000, "gateway": 18001, "worker": 18002, "ollama": 21434}, "ollama": {"exe": "/home/claude/svtest/ollama"}, "drain_timeout_s": 10, "tunnel": {"cloudflared": "/home/claude/svtest/cloudflared"}}, open(D + "/supervisor.json", "w"))
sv = subprocess.Popen([sys.executable, "-m", "supervisor.service"], cwd=os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")), stdout=open(L + "/supervisor.out", "ab"), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
for _ in range(60):
    try: httpx.get(B + "/health", timeout=1); break
    except Exception: time.sleep(0.5)
res = []
def t(n, ok, i=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, str(i)[:150], flush=True)
PW = "Palavra-UI-Supervisor-2026"
try:
    code = open(D + "/ADMIN_SETUP_CODE.txt").read().split()[-1]
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"]); ctx = br.new_context(viewport={"width": 1400, "height": 950}); pg = ctx.new_page(); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        r = ctx.request.post(B + "/admin/api/setup", data={"code": code, "password": PW}, headers=ORI); assert r.ok, r.text()
        pg.goto(B); pg.wait_for_selector(".brand img"); t("logótipo/identidade original preservados", pg.locator(".brand img").count() == 1)
        order = pg.eval_on_selector_all("aside .nav[data-view]", "els=>els.map(e=>e.dataset.view)")
        want = ["ops", "ctrl", "keys", "clients", "reqlive", "amodels", "engs", "lab", "cf", "infra", "vers", "backups", "logs", "secu", "cfgs"]
        idx = [order.index(w) for w in want if w in order]; t("navegação pela ordem pedida", len(idx) == len(want) and idx == sorted(idx), order)
        pg.click(".nav[data-view=ctrl]"); pg.wait_for_selector("#ctrl .card h3", timeout=10000); time.sleep(1.5); pg.screenshot(path=SH + "/c1_ctrl_off.png")
        txt = pg.inner_text("#ctrl"); t("Centro de Controlo com TUDO desligado: mostra 5 componentes Desligado", txt.count("Desligado") >= 5 and "Iniciar Aurora" in txt, txt[:80].replace("\n", " "))
        pg.click("#ctrl button:has-text('Iniciar Aurora')"); pg.wait_for_function("document.querySelector('#ctrl').innerText.split('Ativo').length>=5", timeout=90000); time.sleep(1); pg.screenshot(path=SH + "/c2_ctrl_on.png")
        t("botão Iniciar Aurora: componentes passam a Ativo", pg.inner_text("#ctrl").count("Ativo") >= 4)
        pg.click(".nav[data-view=amodels]"); pg.wait_for_selector("#amodels .card", timeout=8000); time.sleep(1); t("vista Modelos", "aurora-fast" in pg.inner_text("#amodels") or "Ollama" in pg.inner_text("#amodels"))
        pg.click(".nav[data-view=engs]"); pg.wait_for_selector("#engs .card", timeout=8000); time.sleep(4); pg.screenshot(path=SH + "/c3_engines.png"); t("vista Motores com classificação", any(w in pg.inner_text("#engs") for w in ("AVAILABLE", "EXPERIMENTAL", "UNAVAILABLE", "Sem dados")), pg.inner_text("#engs")[:100].replace("\n", " "))
        pg.click(".nav[data-view=clients]"); pg.wait_for_selector("#clients .card", timeout=8000); t("vista Clientes", "Clientes" in pg.inner_text("#clients"))
        pg.click(".nav[data-view=cf]"); pg.wait_for_selector("#cf .card h3", timeout=15000); time.sleep(2); pg.screenshot(path=SH + "/c4_cf.png"); tx = pg.inner_text("#cf")
        t("Acesso externo: página simples (Ativar acesso externo, estado, detalhes técnicos recolhidos)", "Ativar acesso externo" in tx and "Detalhes técnicos" in tx and "Desativado" in tx, tx[:120].replace("\n", " "))
        pg.click("#cf button:has-text('Ativar acesso externo')"); pg.wait_for_selector("#cf .steps", timeout=20000); pg.wait_for_function("document.querySelector('#cf').innerText.includes('Ativação concluída')", timeout=90000); time.sleep(.5); cx = pg.inner_text("#cf")
        t("ativar acesso externo: passos visíveis, endereço e Base URL (/v1) mostrados", "127.0.0.1:18001/v1" in cx and "Copiar Base URL" in cx and "Testar ligação" in cx and "Desativar acesso externo" in cx and pg.locator("#cf .step.ok").count() == 7, cx[:200].replace("\n", " "))
        pg.click("#cf button:has-text('Testar ligação')"); pg.wait_for_function("document.querySelector('#cf').innerText.includes('Responde')", timeout=30000); t("Testar ligação: mostra resultado real", True)
        pg.click(".nav[data-view=backups]"); pg.wait_for_selector("#backups .card", timeout=8000); pg.click("#backups button:has-text('Criar backup agora')"); pg.wait_for_selector("#backups tbody tr td:has-text('aurora-')", timeout=15000)
        pg.click("#backups button:has-text('Verificar')"); time.sleep(1); t("Backups: criar e verificar integridade", "Íntegro" in pg.inner_text("#notice"), pg.inner_text("#notice"))
        pg.click(".nav[data-view=logs]"); pg.wait_for_selector("#lg_out", timeout=8000); pg.select_option("#lg_sel", "core"); time.sleep(1.5); t("Logs: lê registo do núcleo", len(pg.inner_text("#lg_out")) > 5)
        pg.click(".nav[data-view=cfgs]"); pg.wait_for_selector("#cfgs .card h3", timeout=8000); time.sleep(.5); pg.click("#cfgs input[name=sm][value=server]"); time.sleep(1.5)
        t("Configurações: modo SERVIDOR gravado", json.load(open(D + "/supervisor.json"))["startup_mode"] == "server"); pg.click("#cfgs input[name=sm][value=manual]"); time.sleep(1); pg.screenshot(path=SH + "/c5_cfg.png")
        pg.click(".nav[data-view=ctrl]"); pg.wait_for_selector("#ctrl button:has-text('Desligar Aurora')"); pg.click("#ctrl button:has-text('Desligar Aurora')"); pg.wait_for_selector(".modal"); pg.click(".modal button:has-text('Desligar')")
        pg.wait_for_function("document.querySelector('#ctrl').innerText.split('Desligado').length>=4", timeout=90000); time.sleep(1)
        t("Desligar Aurora (com confirmação): tudo Desligado, dashboard continua ativa", pg.inner_text("#ctrl").count("Desligado") >= 3 and httpx.get(B + "/health").status_code == 200); pg.screenshot(path=SH + "/c6_ctrl_stopped.png")
        t("sem erros JavaScript na página", not errs, errs[:2])
        br.close()
finally: kill_all()
print("\n%d/%d aprovados" % (sum(res), len(res))); sys.exit(0 if all(res) else 1)
