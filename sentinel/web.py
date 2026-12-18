"""HTTP do agente: /health (público), /bus (assinado), /estado e /painel (token)."""
from __future__ import annotations

import hmac
import time

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse

from .agent import Agent

PAINEL = """<!doctype html><html lang="pt"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Sentinela · Aurora + ConstruPilot</title><style>
:root{--bg:#f6f3ec;--card:#fff;--ink:#1f2a24;--mut:#6b7468;--ok:#2e7d32;--ko:#b71c1c;--warn:#b8860b;--brand:#2f5d46;--cu:#a8683a}
body{margin:0;font:15px/1.45 system-ui,sans-serif;background:var(--bg);color:var(--ink)}header{padding:16px 20px;background:var(--brand);color:#fff}
h1{margin:0;font-size:18px}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:14px;padding:14px}
.card{background:var(--card);border-radius:12px;padding:14px;box-shadow:0 1px 3px #0001}h2{margin:0 0 6px;font-size:16px;color:var(--cu)}
.pill{display:inline-block;padding:2px 8px;border-radius:99px;font-size:12px;color:#fff}.ok{background:var(--ok)}.ko{background:var(--ko)}.w{background:var(--warn)}
li{margin:4px 0}small,.m{color:var(--mut)}pre{white-space:pre-wrap;font-size:12px;max-height:260px;overflow:auto;background:#f3f1ea;padding:8px;border-radius:8px}
</style></head><body><header><h1>Sentinela — Aurora decide · Claude supervisiona</h1><small id="t"></small></header><main id="m"></main>
<script>
let tok=prompt('Token do painel')||'';
const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
function card(e,nome){if(!e||e.erro)return `<div class=card><h2>${nome}</h2><span class="pill ko">sem resposta</span></div>`;
 const ab=e.abertos.map(i=>`<li><b>#${esc(i.id)}</b> <code>${esc(i.family)}</code> ${esc(i.summary)}</li>`).join('')||'<li class=m>nenhum</li>';
 const vivo=e.leitura.map(f=>`<li><span class="pill ${f.severity=='critica'?'ko':'w'}">${esc(f.family)}</span> ${esc(f.summary)}</li>`).join('')||'<li class=m>tudo verde</li>';
 return `<div class=card><h2>${nome}</h2><span class="pill ${e.abertos.length?'w':'ok'}">${e.abertos.length?e.abertos.length+' abertos':'saudável'}</span>
 <small> cérebro: ${esc(e.cerebro)} · sucesso ${Math.round(e.sucesso*100)}% · par ${esc(e.par_visto_s) ||'∞'} s</small>
 <h3>Agora</h3><ul>${vivo}</ul><h3>Incidentes abertos</h3><ul>${ab}</ul><h3>Diário</h3>
 <pre>${esc(e.diario.map(x=>new Date(x.ts*1000).toLocaleTimeString('pt-PT')+' '+x.kind+' — '+x.text).join('\\n'))}</pre></div>`}
async function go(){const h={Authorization:'Bearer '+tok};
 const [a,b]=await Promise.all(['estado','par/estado'].map(u=>fetch(u,{headers:h}).then(r=>r.ok?r.json():null).catch(()=>null)));
 const meu=a&&a.papel, par=meu=='aurora'?'construpilot':'aurora';
 const E={[meu||'este']:a,[par]:b}; document.getElementById('m').innerHTML=card(E.aurora,'Aurora (GPU)')+card(E.construpilot,'ConstruPilot (.pt · .fr)');
 document.getElementById('t').textContent='atualizado '+new Date().toLocaleTimeString('pt-PT')}
go();setInterval(go,10000);
</script></body></html>"""


def build_app(agent: Agent) -> FastAPI:
    app = FastAPI(title=agent.cfg.name, docs_url=None, redoc_url=None, openapi_url=None)

    def auth(req: Request) -> None:
        tok = agent.cfg.approve_token
        got = req.headers.get("Authorization", "").removeprefix("Bearer ").strip()
        if not tok or not hmac.compare_digest(tok, got):
            raise HTTPException(401)

    @app.get("/health")
    async def health():
        return {"ok": True, "papel": agent.cfg.role}

    @app.post("/bus")
    async def bus(req: Request):
        body = await req.body()
        try:
            msg = agent.bus.verify(body, req.headers)
        except (PermissionError, ValueError) as e:
            raise HTTPException(403, str(e))
        return await agent.on_message(msg)

    @app.get("/estado")
    async def estado(req: Request):
        auth(req)
        m = agent.mem
        return {"papel": agent.cfg.role, "cerebro": "Aurora" if agent.brain.available else "regras",
                "sucesso": m.success_rate(), "leitura": agent.live,
                "par_visto_s": int(time.time() - agent.bus.last_peer_seen) if agent.bus.last_peer_seen else None,
                "abertos": [{k: i[k] for k in ("id", "family", "summary", "opened")} for i in m.open_incidents()],
                "diario": m.events(40)}

    @app.get("/par/estado")
    async def par(req: Request):
        auth(req)
        try:
            async with httpx.AsyncClient(timeout=8) as c:
                r = await c.get(agent.cfg.peer_url.rstrip("/") + "/estado", headers={"Authorization": req.headers.get("Authorization", "")})
                return r.json() if r.status_code == 200 else {"erro": r.status_code}
        except httpx.HTTPError:
            return {"erro": "sem resposta"}

    @app.get("/", response_class=HTMLResponse)
    async def painel():
        return PAINEL

    return app
