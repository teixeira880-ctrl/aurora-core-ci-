"""Navigation timing in REAL headless Chrome (Linux; Ollama SIMULATED). Not a Windows measurement. Measures: click -> heading/title updated, and click -> first real content."""
import json, os, statistics, sys, time
from playwright.sync_api import sync_playwright
C = os.environ.get("AUA_NAV_URL", "http://127.0.0.1:8000"); PW = "Teste-Dashboard-Seguro-123"; D = os.environ.get("AUA_DATA", "/tmp/adm_d"); res = []
def t(n, c, i=""): print(("PASS " if c else "FAIL ") + n, i); res.append(bool(c))
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--no-sandbox"]); ctx = b.new_context(viewport={"width": 1440, "height": 900}); pg = ctx.new_page(); errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)[:120]))
    pg.goto(C); pg.wait_for_selector(".brand img"); f = D + "/ADMIN_SETUP_CODE.txt"
    r = ctx.request.post(C + "/admin/api/setup", data={"code": open(f).read().split()[-1], "password": PW}, headers={"Origin": C}) if os.path.exists(f) else ctx.request.post(C + "/admin/api/login", data={"password": PW}, headers={"Origin": C})
    assert r.status == 200; pg.reload(); pg.wait_for_selector(".brand img"); time.sleep(1.5)
    views = pg.eval_on_selector_all(".nav[data-view]", "e=>e.map(x=>[x.dataset.view,x.textContent.replace(/^\\S\\s*/,'').trim()])")
    JS = """async ([v])=>{const n=document.querySelector('.nav[data-view='+v+']');const t0=performance.now();n.click();
      const h=document.getElementById('heading');let t1=null,t2=null;const sec=document.getElementById(v);
      for(let i=0;i<400;i++){ if(t1===null&&sec&&sec.classList.contains('active'))t1=performance.now()-t0;
        if(t2===null&&sec&&sec.classList.contains('active')&&sec.firstElementChild&&!sec.classList.contains('loading')){t2=performance.now()-t0;break}
        await new Promise(r=>setTimeout(r,10))}
      return [t1,t2,h.textContent,document.title]}"""
    rows = []
    for rnd in (1, 2):
        for v, label in views:
            r = pg.evaluate(JS, [v]); rows.append((rnd, v, r)); time.sleep(0.25)
    for rnd in (1, 2):
        sw = sorted((r[0] or 9999) for q, v, r in rows if q == rnd); ct = sorted((r[1] or 9999) for q, v, r in rows if q == rnd)
        print("ronda %d: troca de página mediana %.0f ms, máx %.0f ms | conteúdo real mediana %.0f ms, máx %.0f ms (n=%d)" % (rnd, statistics.median(sw), sw[-1], statistics.median(ct), ct[-1], len(sw)))
    bad = [(v, r) for q, v, r in rows if r[0] is None or r[0] > 200]; t("troca de página (vista ativa) < 200 ms em todas as vistas, 2 rondas (Linux)", not bad, bad[:3])
    nm = {v: l for v, l in views}; bt = [(v, r[2]) for q, v, r in rows if not r[2]]; t("todas as páginas têm título (cabeçalho) e <title>", not bt and all(r[3].startswith("Aurora") for q, v, r in rows), bt[:3])
    t("cabeçalho 'Chaves API'", any(v == "keys" and r[2] == "Chaves API" for q, v, r in rows))
    slow = sorted(((r[1] or 9999, v) for q, v, r in rows if q == 2), reverse=True)[:3]; print("mais lentas (ronda 2, conteúdo real):", slow)
    t("sem erros JavaScript durante a navegação completa", not errs, errs[:3])
print("%d/%d" % (sum(res), len(res))); sys.exit(0 if all(res) else 1)
