"""Agente «Design»: percorre o ConstruPilot como um utilizador (computador e telemóvel) e mede o que torna a plataforma
difícil: páginas lentas, erros, conteúdo que sai do ecrã no telemóvel, botões pequenos demais, páginas com elementos
a mais (complexidade), palavras na língua errada (francês no .pt, português no .fr).

Entra com a conta de testes bancada@construpilot.pt (sessão temporária, apagada no fim). Só lê e mede: não clica em
botões que alterem dados.
"""
from __future__ import annotations

import json
import re
import shlex
import time

import httpx

FR_NO_PT = re.compile(r"\b(Devis|Chantiers?|Bienvenue|Tableau de bord|Enregistrer|Télécharger|Paramètres|Factures?|Déconnexion|"
                      r"Rechercher|Ajouter|Supprimer|Annuler|Valider|Connexion|Mot de passe|Entreprise|Métré|Ouvrages?)\b")
PT_NO_FR = re.compile(r"\b(Orçamentos?|Obras?|Bem-vindo|Guardar|Descarregar|Definições|Faturas?|Pesquisar|Adicionar|Eliminar|"
                      r"Cancelar|Palavra-passe|Empresa|Medições|Estaleiro)\b")
EXCLUIR = re.compile(r":|\*|admin|logout|delete|deletion|reset|demo-entrar|demo/entrar|/e/|stand|corbeille")
REPO = {"pt": "teixeira880-ctrl/constrpilot-pt-CLT", "fr": "teixeira880-ctrl/construpilot.fr_1"}

SESSAO = r'''
import os, uuid, datetime
from pymongo import MongoClient
db = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=8000)[os.environ["DB_NAME"]]
u = db.users.find_one({"email": "bancada@construpilot.pt"}, {"_id": 0, "user_id": 1})
if not u: print("SEM_CONTA")
else:
    t = "st_" + uuid.uuid4().hex; agora = datetime.datetime.now(datetime.timezone.utc)
    db.user_sessions.insert_one({"user_id": u["user_id"], "session_token": t, "created_at": agora,
                                 "expires_at": agora + datetime.timedelta(hours=2), "origem": "sentinela-design"})
    print("TOKEN=" + t)
'''
APAGAR = r'''
import os
from pymongo import MongoClient
db = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=8000)[os.environ["DB_NAME"]]
print("apagadas", db.user_sessions.delete_many({"origem": "sentinela-design"}).deleted_count)
'''

MEDIR_JS = r'''() => {
  const vis = e => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && s.display !== "none" && r.bottom > 0 && r.top < innerHeight * 3; };
  const clic = [...document.querySelectorAll('a,button,[role=button],input,select,textarea')].filter(vis);
  const pequenos = clic.filter(e => { const r = e.getBoundingClientRect(); return (r.width < 32 || r.height < 32) && !['INPUT','SELECT','TEXTAREA'].includes(e.tagName); });
  return { overflow: document.documentElement.scrollWidth > innerWidth + 4, interativos: clic.length, pequenos: pequenos.length,
           titulo: document.title, texto: (document.body.innerText || "").slice(0, 20000), vazio: (document.body.innerText || "").trim().length < 40 };
}'''


async def rotas(site: str, token: str | None) -> list[str]:
    try:
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.get(f"https://api.github.com/repos/{REPO[site]}/contents/frontend/src/App.js", params={"ref": "producao-scaleway"},
                            headers={"Authorization": "Bearer " + token, "Accept": "application/vnd.github.raw"} if token else {})
            if r.status_code == 200:
                return sorted({p for p in re.findall(r'path="(/[^"]*)"', r.text) if not EXCLUIR.search(p)})
    except httpx.HTTPError:
        pass
    return ["/", "/dashboard", "/assistant", "/chantiers", "/devis", "/clients", "/bibliotheque", "/apps", "/compte"]


async def sessao(shell, container: str) -> str | None:
    rc, o = await shell.run(f"docker exec {container} python -c {shlex.quote(SESSAO)}", 60)
    m = re.search(r"TOKEN=(st_[0-9a-f]+)", o)
    return m.group(1) if m else None


async def apagar_sessao(shell, container: str) -> None:
    await shell.run(f"docker exec {container} python -c {shlex.quote(APAGAR)}", 60)


async def auditar(base: str, site: str, paginas: list[str], token_sessao: str | None, pausa: float = 2.0) -> list[dict]:
    """Uma visita por página em computador e em telemóvel. Devolve as medições."""
    from playwright.async_api import async_playwright
    host = re.sub(r"^https?://", "", base).split("/")[0]
    out = []
    async with async_playwright() as p:
        nav = await p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
        for nome, vp, movel in (("computador", {"width": 1366, "height": 820}, False), ("telemóvel", {"width": 390, "height": 844}, True)):
            ctx = await nav.new_context(viewport=vp, is_mobile=movel, has_touch=movel, locale="pt-PT" if site == "pt" else "fr-FR")
            if token_sessao:
                await ctx.add_cookies([{"name": "session_token", "value": token_sessao, "domain": host, "path": "/", "secure": True, "httpOnly": True}])
            pg = await ctx.new_page()
            atual = {"erros": [], "falhas": []}
            pg.on("console", lambda m: atual["erros"].append(m.text[:160]) if m.type == "error" else None)
            pg.on("response", lambda r: atual["falhas"].append(f"{r.status} {r.url.split(host)[-1][:80]}")
                  if r.status >= 400 and host in r.url and r.status != 401 else None)
            for rota in paginas:
                atual["erros"], atual["falhas"] = [], []
                t = time.time()
                try:
                    await pg.goto(base.rstrip("/") + rota, wait_until="domcontentloaded", timeout=30000)
                    try:
                        await pg.wait_for_load_state("networkidle", timeout=15000)
                    except Exception:  # noqa: BLE001
                        pass
                    m = await pg.evaluate(MEDIR_JS)
                    seg = round(time.time() - t, 1)
                    lingua = sorted(set((FR_NO_PT if site == "pt" else PT_NO_FR).findall(m["texto"])))[:6]
                    out.append({"rota": rota, "ecra": nome, "s": seg, "overflow": m["overflow"], "interativos": m["interativos"],
                                "pequenos": m["pequenos"], "lingua": lingua, "erros": atual["erros"][:5], "falhas": atual["falhas"][:5],
                                "vazio": m["vazio"]})
                except Exception as e:  # noqa: BLE001
                    out.append({"rota": rota, "ecra": nome, "s": round(time.time() - t, 1), "falhou": type(e).__name__})
                await pg.wait_for_timeout(int(pausa * 1000))      # devagar: nunca pesar no servidor dos clientes
            await ctx.close()
        await nav.close()
    return out


def problemas(site: str, med: list[dict]) -> list[tuple[int, str]]:
    """(peso, frase) — quanto maior o peso, mais o utilizador sente."""
    s = {"pt": "construpilot.pt", "fr": "construpilot.fr"}[site]
    out = []
    for m in med:
        r, e = m["rota"], m["ecra"]
        if m.get("falhou"):
            out.append((9, f"{s}{r} ({e}): a página não abre ({m['falhou']})"))
            continue
        if m["falhas"]:
            out.append((8, f"{s}{r} ({e}): pedidos com erro ao abrir a página ({', '.join(m['falhas'][:2])})"))
        if m["erros"]:
            out.append((6, f"{s}{r} ({e}): {len(m['erros'])} erro(s) de programação na página"))
        if m["vazio"]:
            out.append((7, f"{s}{r} ({e}): a página aparece praticamente vazia"))
        if m["s"] > 4:
            out.append((5 if m["s"] < 8 else 7, f"{s}{r} ({e}): demora {m['s']:.0f} s a abrir"))
        if e == "telemóvel" and m["overflow"]:
            out.append((6, f"{s}{r}: no telemóvel o conteúdo sai do ecrã (é preciso deslizar para o lado)"))
        if e == "telemóvel" and m["pequenos"] >= 6:
            out.append((3, f"{s}{r}: no telemóvel há {m['pequenos']} botões ou ligações pequenos demais para o dedo"))
        if m["interativos"] >= 90 and e == "computador":
            out.append((3, f"{s}{r}: página carregada ({m['interativos']} botões e campos ao mesmo tempo) — candidata a simplificar"))
        if m["lingua"]:
            out.append((5, f"{s}{r} ({e}): palavras na língua errada: {', '.join(m['lingua'])}"))
    seen, uniq = set(), []
    for p, f in sorted(out, key=lambda x: -x[0]):
        if f not in seen:
            seen.add(f)
            uniq.append((p, f))
    return uniq
