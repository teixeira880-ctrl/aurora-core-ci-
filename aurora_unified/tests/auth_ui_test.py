"""Headless Chrome against a REAL core (port 8200, fresh data): first-run password setup, login, original views via session, logout, change password, recovery."""
import os, sys, time, subprocess, signal, shutil, httpx
from playwright.sync_api import sync_playwright
D = "/tmp/authui_d"; PORT = 8200; B = "http://127.0.0.1:%d" % PORT; SH = "/tmp/shots"; os.makedirs(SH, exist_ok=True)
shutil.rmtree(D, ignore_errors=True); os.makedirs(D)
env = {**os.environ, "AUA_DATA": D, "AUA_LOGS": D + "/l", "AURORA_API_KEY": "core-internal-key-abc"}
p = subprocess.Popen([sys.executable, "-m", "uvicorn", "server.main:app", "--host", "127.0.0.1", "--port", str(PORT)], cwd=os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")), env=env, stdout=open(D + "/c.out", "wb"), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
for _ in range(60):
    try: httpx.get(B + "/health", timeout=1); break
    except Exception: time.sleep(0.5)
res = []
def t(n, ok, i=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, str(i)[:140], flush=True)
PW, PW2 = "Palavra-Admin-Muito-Segura-1", "Nova-Palavra-Admin-Segura-2"
try:
    code = open(D + "/ADMIN_SETUP_CODE.txt").read().split()[-1]
    with sync_playwright() as pw:
        br = pw.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"]); pg = br.new_context(viewport={"width": 1300, "height": 900}).new_page(); errs = []
        pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto(B); pg.wait_for_selector(".brand img"); pg.click(".nav[data-view=ops]"); pg.wait_for_selector("#adminlogin", timeout=8000)
        t("primeira utilização: ecrã de definir palavra-passe", "Definir a palavra-passe" in pg.inner_text("#adminlogin")); pg.screenshot(path=SH + "/a1_setup.png")
        pg.fill("#adminlogin input[placeholder^=Código]", code); pg.fill("#adminlogin input[placeholder^='Nova']", PW); pg.fill("#adminlogin input[placeholder^=Repetir]", PW + "x"); pg.click("#adminlogin button.primary"); time.sleep(.5)
        t("palavras-passe diferentes recusadas", "não coincidem" in pg.inner_text("#adminlogin"))
        pg.fill("#adminlogin input[placeholder^=Repetir]", PW); pg.click("#adminlogin button.primary"); pg.wait_for_selector("#adminlogin", state="detached", timeout=8000)
        t("palavra-passe definida e sessão aberta (UI)", True)
        pg.wait_for_selector("#o1:not(:text('—'))", timeout=10000); t("vista Operação carrega dados reais depois do login", True)
        pg.click(".nav[data-view=overview]"); time.sleep(4); pg.screenshot(path=SH + "/a2_overview.png")
        t("vista original (Visão geral) funciona pela sessão, sem a chave do núcleo", pg.inner_text("#status") != "" and pg.evaluate("key") != "core-internal-key-abc", pg.inner_text("#status")[:40])
        pg.click(".nav[data-view=secu]"); pg.wait_for_selector("#secu .card h3", timeout=8000); time.sleep(.5); pg.screenshot(path=SH + "/a3_secu.png"); t("vista Segurança", "Terminar sessão" in pg.inner_text("#secu") and "Três credenciais" in pg.inner_text("#secu"))
        pg.fill("#secu input[placeholder='Palavra-passe atual']", PW); pg.fill("#secu input[placeholder^='Nova']", PW2); pg.fill("#secu input[placeholder^=Repetir]", PW2); pg.click("#secu button:has-text('Alterar palavra-passe')"); time.sleep(1)
        t("alterar palavra-passe pela dashboard", httpx.post(B + "/admin/api/login", json={"password": PW2}, headers={"Origin": B}).status_code == 200)
        pg.click("#secu button:has-text('Terminar sessão')"); pg.wait_for_selector(".brand img"); time.sleep(1)
        pg.click(".nav[data-view=ops]"); pg.wait_for_selector("#adminlogin", timeout=8000); t("após logout volta a pedir autenticação", "Introduza a palavra-passe" in pg.inner_text("#adminlogin")); pg.screenshot(path=SH + "/a4_login.png")
        pg.fill("#adminlogin input[type=password]", PW); pg.click("#adminlogin button.primary"); time.sleep(.8); t("palavra-passe antiga recusada na UI", "inválidas" in pg.inner_text("#adminlogin"))
        pg.fill("#adminlogin input[type=password]", PW2); pg.click("#adminlogin button.primary"); pg.wait_for_selector("#adminlogin", state="detached", timeout=8000); t("login com a nova palavra-passe", True)
        t("sem erros JS", not errs, errs[:2]); br.close()
finally:
    try: os.killpg(p.pid, signal.SIGTERM)
    except Exception: pass
print("%d/%d" % (sum(res), len(res))); sys.exit(0 if all(res) else 1)
