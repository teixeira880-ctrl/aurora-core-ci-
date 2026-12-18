"""Testes diários como um utilizador real, nas duas apps.

ConstruPilot: a bancada do próprio ConstruPilot (conta bancada@construpilot.pt, nunca contas de clientes) abre todas as
páginas e faz pedidos reais ao Assistente (preço, leitura de imagem, mapa de quantidades, maquete + orçamento). Aqui só
se lhe acrescenta a medição do tempo de cada página: a referência de produção nunca é tocada (corre numa cópia).

Aurora: perguntas típicas de utilizador (PT e FR, construção, cálculo, escrita), só quando a GPU já está ligada.
"""
from __future__ import annotations

import json
import re
import shlex
import time

import httpx

SNIPPET_BANCADA = r'''
import asyncio, json, shutil, sys, tempfile
from pathlib import Path
sys.path.insert(0, "/app/backend")
import bancada.smoke as S
d = Path(tempfile.mkdtemp())
if S.REF_DIR.exists(): shutil.copytree(S.REF_DIR, d, dirs_exist_ok=True)
S.REF_DIR = d                                     # a referência de produção nunca é alterada
r = asyncio.run(S.correr(BASE, True))
res = json.loads((d / ("smoke_%s.json" % r["site"])).read_text())
lentas = sorted([(p, v.get("t", 0)) for p, v in res.items() if not p.startswith("IA:") and v.get("t", 0) >= LENTO],
                key=lambda x: -x[1])[:12]
ia = {p: v for p, v in res.items() if p.startswith("IA:")}
shutil.rmtree(d, ignore_errors=True)
print("JSON=" + json.dumps(dict(r, lentas=lentas, ia=ia), ensure_ascii=False))
'''

NOMES_IA = {"IA:assistente_preco": "pergunta de preço", "IA:assistente_visao": "leitura de uma imagem",
            "IA:mapa_quantidades_pc": "mapa de quantidades de um processo", "IA:maquete_orcamento": "maquete e orçamento de uma moradia"}


async def bancada_utilizador(shell, container: str, base: str, lento_s: float = 5.0) -> dict:
    code = SNIPPET_BANCADA.replace("BASE", repr(base)).replace("LENTO", str(lento_s))
    rc, o = await shell.run(f"docker exec {container} sh -c {shlex.quote('cd /app/backend && timeout 1500 python -c ' + shlex.quote(code))}", 1600)
    m = re.search(r"JSON=(\{.*\})", o)
    if not m:
        return {"erro": (o or "sem resposta")[-300:]}
    try:
        return json.loads(m.group(1))
    except ValueError:
        return {"erro": "resultado ilegível"}


def resumo_bancada(site: str, r: dict) -> tuple[str, list[str], list[str]]:
    """(frase para a conversa, problemas a corrigir, melhorias sugeridas)"""
    if "erro" in r:
        return f"🧪 Teste diário em {site}: não consegui correr o teste ({r['erro'][:120]}).", [f"o teste diário de {site} não correu"], []
    ia = r.get("ia", {})
    ok_ia = [NOMES_IA.get(k, k) + (" ✓" if v.get("s", 599) < 300 else " ✗") for k, v in ia.items()]
    problemas = [f"{site}: a página {p} deu erro" for p in r.get("lista_5xx", []) if not p.startswith("IA:")]
    problemas += [f"{site}: o Assistente falhou a {NOMES_IA.get(k, k)}" + (f" (faltou: {', '.join(v.get('falta', []))})" if v.get("falta") else "")
                  for k, v in ia.items() if v.get("s", 599) >= 300]
    melhorias = [f"{site}: a página {p} demora {t:.0f} s a abrir" for p, t in r.get("lentas", [])]
    melhorias += [f"{site}: o Assistente demorou {v['t']:.0f} s na {NOMES_IA.get(k, k)}" for k, v in ia.items()
                  if v.get("s", 599) < 300 and v.get("t", 0) > 120]
    frase = (f"🧪 Teste diário como utilizador em {site}: abri {r.get('rotas', 0)} páginas e pedidos, "
             f"{r.get('ok_2xx', 0)} correram bem, {r.get('erros_5xx', 0)} com erro. Assistente: {', '.join(ok_ia) or 'sem pedidos'}. "
             + (f"Páginas lentas: {len(r.get('lentas', []))}." if r.get("lentas") else "Nenhuma página lenta."))
    return frase, problemas, melhorias


# ------------------------------------------------------------------ Aurora como utilizadora
PERGUNTAS_AURORA = [
    ("pt_preco", "Quanto custa, em média, o m² de construção de uma moradia em Portugal? Responde em duas frases.", [r"\d", r"€|euros?"], "pt"),
    ("pt_calculo", "Tenho 3 paredes de 4,5 m por 2,7 m. Quantos m² de parede tenho ao todo? Diz só o resultado e a conta.", [r"36[,.]45"], "pt"),
    ("fr_norme", "Quelle est la hauteur minimale d'un garde-corps en France pour un balcon ? Réponds en une phrase.", [r"1[,.]0|100\s*cm|1 m"], "fr"),
    ("pt_email", "Escreve um email curto a um cliente a marcar uma visita à obra amanhã às 10h.", [r"10", r"obra"], "pt"),
]
PT = re.compile(r"\b(não|você|está|são|também|obra|preço|para|uma|com|do|da|dos|das|que|em|no|na)\b|ção\b|ões\b", re.I)
FR = re.compile(r"\b(est|une|des|pour|le|la|les|du|que|dans|avec|sur|hauteur|être)\b", re.I)


def lingua_certa(txt: str, lingua: str) -> bool:
    """Só é «língua errada» se houver frases e mais palavras da outra língua do que da pedida (respostas curtas passam)."""
    n_pt, n_fr = len(PT.findall(txt)), len(FR.findall(txt))
    if len(txt.split()) < 8:
        return True
    return (n_pt >= n_fr) if lingua == "pt" else (n_fr >= n_pt)


async def aurora_utilizadora(base: str, key: str, modelo: str = "aurora-pro") -> list[dict]:
    out = []
    async with httpx.AsyncClient(timeout=180) as c:
        for nome, pergunta, deve, lingua in PERGUNTAS_AURORA:
            t = time.time()
            try:
                r = await c.post(base.rstrip("/").removesuffix("/v1") + "/v1/chat/completions", headers={"Authorization": "Bearer " + key},
                                 json={"model": modelo, "temperature": 0.2, "max_tokens": 500,
                                       "messages": [{"role": "user", "content": pergunta}]})
                txt = re.sub(r"<think>.*?</think>", "", r.json()["choices"][0]["message"]["content"], flags=re.S) if r.status_code == 200 else ""
                falta = [d for d in deve if not re.search(d, txt, re.I)]
                lingua_ok = lingua_certa(txt, lingua)
                out.append({"nome": nome, "ok": r.status_code == 200 and not falta and lingua_ok, "s": r.status_code,
                            "t": round(time.time() - t, 1), "falta": falta, "lingua_ok": lingua_ok, "pergunta": pergunta})
            except (httpx.HTTPError, KeyError, ValueError, IndexError) as e:
                out.append({"nome": nome, "ok": False, "s": 599, "t": round(time.time() - t, 1), "erro": type(e).__name__, "pergunta": pergunta})
    return out


def resumo_aurora(res: list[dict]) -> tuple[str, list[str], list[str]]:
    bons = sum(1 for r in res if r["ok"])
    problemas = []
    for r in res:
        if r["ok"]:
            continue
        motivo = ("não respondeu" if r["s"] != 200 else "respondeu na língua errada" if not r.get("lingua_ok", True)
                  else "a resposta não tinha o essencial")
        problemas.append(f"Aurora {motivo} à pergunta «{r['pergunta'][:70]}…»")
    melhorias = [f"Aurora demorou {r['t']:.0f} s a responder à pergunta «{r['pergunta'][:50]}…»" for r in res if r["ok"] and r["t"] > 30]
    media = sum(r["t"] for r in res) / max(1, len(res))
    frase = f"🧪 Teste diário da Aurora como utilizadora: {bons} de {len(res)} respostas certas, {media:.0f} s em média por resposta."
    return frase, problemas, melhorias
