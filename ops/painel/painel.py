"""Painel do registo de pedidos da Aurora (fase 0) + alertas. Lê /var/lib/aurora/data/usage/usage-*.jsonl (um registo por pedido).
Escreve /var/lib/aurora/painel/painel.json e painel.html (HTML autónomo, gráficos SVG) e /var/lib/aurora/painel/alertas.json.
Uso: painel.py [dias=14]   (corre de 10 em 10 min por um timer)
Custo por pedido = custo diário da GPU (EUR_HORA × 24, só a parte fixa) ÷ pedidos do dia — estimativa, não fatura."""
import glob, html, json, math, os, sys, time
from collections import Counter, defaultdict

DIR = os.environ.get("AURORA_USAGE_DIR", "/var/lib/aurora/data/usage"); OUT = os.environ.get("AURORA_PAINEL_DIR", "/var/lib/aurora/painel")
EUR_HORA = float(os.environ.get("AURORA_GPU_EUR_HORA", "2.73")); DIAS = int(sys.argv[1]) if len(sys.argv) > 1 else 14
LIMITES = {"erro5xx_pct_1h": 5.0, "p95_conversa_s_1h": 30.0, "sem_pedidos_h": 3.0, "custo_dia_eur": float(os.environ.get("AURORA_ORCAMENTO_DIA", "80"))}


def grupo(p):
    p = p or ""
    for g, pref in (("conversa", "/v1/chat"), ("conversa", "/v1/responses"), ("imagens", "/v1/images"), ("video", "/v1/videos"), ("embeddings", "/v1/embeddings"),
                    ("ficheiros", "/v1/files"), ("tarefas", "/v1/tasks"), ("aurora", "/v1/aurora"), ("audio", "/v1/audio"), ("modelos", "/v1/models")):
        if p.startswith(pref): return g
    return "outros"


def pct(v, q):
    if not v: return None
    v = sorted(v); i = max(0, min(len(v) - 1, math.ceil(q * len(v)) - 1)); return v[i]


def carregar(desde):
    regs = []
    for f in sorted(glob.glob(DIR + "/usage-*.jsonl")):
        try:
            for l in open(f, encoding="utf-8"):
                try:
                    e = json.loads(l)
                    if e.get("t", 0) >= desde and e.get("m") not in ("PING",) and not e.get("l"): regs.append(e)
                except ValueError: continue
        except OSError: continue
    return regs


def resumo(regs, agora):
    dias = defaultdict(lambda: {"pedidos": 0, "erros5xx": 0, "recusas4xx": 0, "tokens_in": 0, "tokens_out": 0, "ms": defaultdict(list)})
    motores = Counter(); chaves = Counter(); recusas = Counter(); erros = Counter()
    for e in regs:
        d = time.strftime("%Y-%m-%d", time.localtime(e["t"])); x = dias[d]; s = e.get("s", 0); g = grupo(e.get("p"))
        x["pedidos"] += 1; x["tokens_in"] += e.get("ti", 0); x["tokens_out"] += e.get("to", 0)
        if s >= 500: x["erros5xx"] += 1; erros[e.get("er") or e.get("rj") or str(s)] += 1
        elif s >= 400: x["recusas4xx"] += 1; recusas[e.get("rj") or str(s)] += 1
        if s == 200 and e.get("ms") is not None: x["ms"][g].append(e["ms"])
        for m in e.get("en", []): motores[m] += 1
        chaves[e.get("k", "?")[:12]] += 1
    tab = []
    for d in sorted(dias):
        x = dias[d]
        hoje = d == time.strftime("%Y-%m-%d", time.localtime(agora))
        horas = (time.localtime(agora).tm_hour + time.localtime(agora).tm_min / 60) if hoje else 24      # o dia de hoje conta só as horas já passadas
        custo = EUR_HORA * max(horas, 0.25)
        tab.append({"dia": d, "pedidos": x["pedidos"], "erros5xx": x["erros5xx"], "recusas4xx": x["recusas4xx"], "tokens": x["tokens_in"] + x["tokens_out"],
                    "p50_conversa_s": round((pct(x["ms"]["conversa"], .5) or 0) / 1000, 1), "p95_conversa_s": round((pct(x["ms"]["conversa"], .95) or 0) / 1000, 1),
                    "custo_gpu_eur": round(custo, 2), "custo_por_pedido_eur": round(custo / x["pedidos"], 4) if x["pedidos"] else None,
                    "p95_s_por_grupo": {g: round(pct(v, .95) / 1000, 1) for g, v in x["ms"].items() if v}})
    # última hora, para os alertas
    h = [e for e in regs if e["t"] >= agora - 3600]
    conv = [e["ms"] for e in h if grupo(e.get("p")) == "conversa" and e.get("s") == 200 and e.get("ms") is not None]
    ult = max((e["t"] for e in regs), default=0)
    hora = {"pedidos": len(h), "erro5xx_pct": round(100 * sum(1 for e in h if e.get("s", 0) >= 500) / len(h), 1) if h else 0.0,
            "p95_conversa_s": round((pct(conv, .95) or 0) / 1000, 1), "horas_sem_pedidos": round((agora - ult) / 3600, 1) if ult else None}
    alertas = []
    if h and hora["erro5xx_pct"] > LIMITES["erro5xx_pct_1h"] and len(h) >= 20: alertas.append("Erros 5xx na última hora: %.1f %% (limite %.0f %%)" % (hora["erro5xx_pct"], LIMITES["erro5xx_pct_1h"]))
    if hora["p95_conversa_s"] > LIMITES["p95_conversa_s_1h"] and len(conv) >= 10: alertas.append("Latência p95 da conversa na última hora: %.1f s (limite %.0f s)" % (hora["p95_conversa_s"], LIMITES["p95_conversa_s_1h"]))
    hl = time.localtime(agora).tm_hour
    if hora["horas_sem_pedidos"] is not None and hora["horas_sem_pedidos"] > LIMITES["sem_pedidos_h"] and 8 <= hl <= 20:
        alertas.append("Sem pedidos há %.1f h em horário de trabalho" % hora["horas_sem_pedidos"])
    if EUR_HORA * 24 > LIMITES["custo_dia_eur"]: alertas.append("Custo diário da GPU (%.0f €) acima do orçamento (%.0f €)" % (EUR_HORA * 24, LIMITES["custo_dia_eur"]))
    return {"gerado": time.strftime("%Y-%m-%d %H:%M", time.localtime(agora)), "dias": tab, "ultima_hora": hora, "alertas": alertas, "limites": LIMITES,
            "motores": motores.most_common(15), "chaves": chaves.most_common(10), "recusas": recusas.most_common(10), "erros": erros.most_common(10), "eur_hora": EUR_HORA}


def svg_barras(dados, chave, titulo, unidade=""):
    if not dados: return ""
    W, H, m = 640, 180, 34; vals = [d[chave] or 0 for d in dados]; mx = max(vals) or 1; bw = (W - 2 * m) / len(vals)
    barras = "".join(f'<rect x="{m + i * bw + 2:.1f}" y="{H - 24 - (v / mx) * (H - 50):.1f}" width="{max(1, bw - 4):.1f}" height="{(v / mx) * (H - 50):.1f}" fill="#2e6b4f"><title>{d["dia"]}: {v}{unidade}</title></rect>'
                     for i, (d, v) in enumerate(zip(dados, vals)))
    eixo = "".join(f'<text x="{m + i * bw + bw / 2:.1f}" y="{H - 8}" font-size="10" text-anchor="middle" fill="#666">{d["dia"][5:]}</text>' for i, d in enumerate(dados) if len(dados) <= 16 or i % 2 == 0)
    return (f'<figure><figcaption>{html.escape(titulo)} (máx. {mx}{unidade})</figcaption><svg viewBox="0 0 {W} {H}" width="100%" role="img" aria-label="{html.escape(titulo)}">'
            f'<line x1="{m}" y1="{H - 24}" x2="{W - m}" y2="{H - 24}" stroke="#bbb"/>{barras}{eixo}</svg></figure>')


def pagina(r):
    hj = r["dias"][-1] if r["dias"] else {}
    lin = "".join(f'<tr><td>{d["dia"]}</td><td>{d["pedidos"]}</td><td>{d["erros5xx"]}</td><td>{d["recusas4xx"]}</td><td>{d["p50_conversa_s"]}</td><td>{d["p95_conversa_s"]}</td>'
                  f'<td>{d["tokens"]}</td><td>{d["custo_por_pedido_eur"] if d["custo_por_pedido_eur"] is not None else "—"}</td></tr>' for d in reversed(r["dias"]))
    al = "".join(f"<li>{html.escape(a)}</li>" for a in r["alertas"]) or "<li>Sem alertas.</li>"
    lst = lambda xs: "".join(f"<tr><td>{html.escape(str(a))}</td><td>{b}</td></tr>" for a, b in xs) or "<tr><td colspan=2>—</td></tr>"
    return f"""<!doctype html><html lang="pt"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Aurora — painel de pedidos</title>
<style>body{{font-family:system-ui,sans-serif;margin:24px;color:#1c2420;max-width:980px}}h1{{font-size:22px}}table{{border-collapse:collapse;margin:8px 0 20px}}td,th{{border-bottom:1px solid #ddd;padding:4px 10px;text-align:right;white-space:nowrap}}td:first-child,th:first-child{{text-align:left}}
.al{{background:#fff4e5;border-left:4px solid #d9822b;padding:8px 16px}}.ok{{background:#eef7f1;border-left:4px solid #2e6b4f}}figure{{margin:0 0 16px}}figcaption{{font-size:13px;color:#444}}.g{{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:16px}}</style>
<h1>Aurora — painel de pedidos</h1><p>Gerado em {r["gerado"]} · última hora: {r["ultima_hora"]["pedidos"]} pedidos, {r["ultima_hora"]["erro5xx_pct"]} % de erros 5xx, p95 da conversa {r["ultima_hora"]["p95_conversa_s"]} s · hoje: {hj.get("pedidos", 0)} pedidos</p>
<ul class="{'al' if r['alertas'] else 'al ok'}">{al}</ul>
{svg_barras(r["dias"], "pedidos", "Pedidos por dia")}{svg_barras(r["dias"], "p95_conversa_s", "Latência p95 da conversa por dia", " s")}
<table><tr><th>Dia</th><th>Pedidos</th><th>Erros 5xx</th><th>Recusas 4xx</th><th>p50 conversa (s)</th><th>p95 conversa (s)</th><th>Tokens</th><th>Custo GPU por pedido (€)</th></tr>{lin}</table>
<div class="g"><div><b>Motores mais usados</b><table>{lst(r["motores"])}</table></div><div><b>Recusas (4xx)</b><table>{lst(r["recusas"])}</table></div><div><b>Erros (5xx)</b><table>{lst(r["erros"])}</table></div></div>
<p style="font-size:12px;color:#666">Custo por pedido = {r["eur_hora"]} €/h × 24 ÷ pedidos do dia (estimativa da parte fixa da GPU, não é fatura). Limites dos alertas: {html.escape(json.dumps(r["limites"], ensure_ascii=False))}.</p></html>"""


if __name__ == "__main__":
    agora = time.time(); r = resumo(carregar(agora - DIAS * 86400), agora)
    os.makedirs(OUT, exist_ok=True)
    json.dump(r, open(OUT + "/painel.json", "w"), indent=1, ensure_ascii=False)
    open(OUT + "/painel.html", "w", encoding="utf-8").write(pagina(r))
    ant = []
    try: ant = json.load(open(OUT + "/alertas.json")).get("alertas", [])
    except Exception: pass
    json.dump({"gerado": r["gerado"], "alertas": r["alertas"], "novos": [a for a in r["alertas"] if a not in ant]}, open(OUT + "/alertas.json", "w"), indent=1, ensure_ascii=False)
    print("painel:", len(r["dias"]), "dias,", sum(d["pedidos"] for d in r["dias"]), "pedidos,", len(r["alertas"]), "alertas")
