"""Perguntas do Martinho na conversa fixa: os agentes respondem com dados reais, em português simples.

Os agentes leem o estado e as estatísticas das duas apps (saúde dos sites, casos abertos, sessões, contas, estudos,
coleções da base de dados, GPU, modelos). Só contagens e estados: nunca o conteúdo pessoal dos clientes, nunca escrita.
"""
from __future__ import annotations

import json
import re
import shlex

PERGUNTA = re.compile(r"\?\s*$|^\s*(est[aá]|est[aã]o|h[aá]|houve|ouve|ouveram|houveram|quant[oa]s?|qual|quais|como|quando|onde|porqu[eê]|o que|"
                      r"que |tens|temos|podes|consegues|vej[ao]m?|v[eê]|verific\w*|confirm\w*|diz-me|diga|mostra|lista|resum\w*)\b", re.I)

# coleções que nunca são lidas (segredos e dados de autenticação)
COLECOES_PROIBIDAS = re.compile(r"password|reset|two_fa|otp|token|secret|known_devices|api_key|credential", re.I)

SNIPPET_CP = r'''
import os, json, datetime
from pymongo import MongoClient
try:
    from zoneinfo import ZoneInfo
    agora = datetime.datetime.now(ZoneInfo("Europe/Paris"))
except Exception:
    agora = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1)
t0 = agora.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(datetime.timezone.utc)
db = MongoClient(os.environ["MONGO_URL"], serverSelectionTimeoutMS=8000)[os.environ["DB_NAME"]]
def desde(campo="created_at"):
    return {"$or": [{campo: {"$gte": t0}}, {campo: {"$gte": t0.isoformat()[:19]}}]}
out = {}
try:
    out["sessoes_iniciadas_hoje"] = db.user_sessions.count_documents(desde())
    out["pessoas_que_entraram_hoje"] = len(db.user_sessions.distinct("user_id", desde()))
except Exception as e: out["sessoes_erro"] = str(e)[:80]
try:
    out["contas_total"] = db.users.count_documents({})          # contagem exata (a estimativa pode mentir após paragens bruscas)
    out["contas_novas_hoje"] = db.users.count_documents(desde())
except Exception as e: out["contas_erro"] = str(e)[:80]
proib = __import__("re").compile(PROIB, __import__("re").I)
col = {}
for c in sorted(db.list_collection_names()):
    if proib.search(c): continue
    try:
        n = db[c].estimated_document_count()
        n = db[c].count_documents({}) if n < 2000000 else n
        h = db[c].count_documents(desde()) if n < 2000000 else None
        if n: col[c] = [n, h]
    except Exception: pass
out["colecoes"] = col
print("JSON=" + json.dumps(out, default=str))
'''


INSTRUCAO = re.compile(r"^\s*(quero|queria|gostava|deves|devem|tens de|t[eê]m de|regra|nota|anota|lembra|lembrem|a partir de agora|"
                       r"daqui em diante|sempre|nunca|n[aã]o (fa[cç]as|fa[cç]am|mexas|mexam|voltes|voltem)|prioridade)\b", re.I)


def e_pergunta(texto: str) -> bool:
    """Tudo tem resposta, exceto instruções para o futuro (essas ficam como indicação)."""
    t = texto.strip()
    if PERGUNTA.search(t):
        return True
    return not INSTRUCAO.search(t)


async def metricas_cp(shell, container: str) -> dict:
    code = SNIPPET_CP.replace("PROIB", repr(COLECOES_PROIBIDAS.pattern))
    rc, o = await shell.run(f"docker exec {container} python -c {shlex.quote(code)}", 60)
    m = re.search(r"JSON=(\{.*\})", o)
    try:
        return json.loads(m.group(1)) if m else {"erro": o[-200:]}
    except ValueError:
        return {"erro": "resposta ilegível"}


def resumo_metricas(site: str, m: dict) -> str:
    if "erro" in m:
        return f"{site}: não consegui ler a base de dados ({m['erro'][:80]})"
    partes = []
    if "sessoes_iniciadas_hoje" in m:
        partes.append(f"{m['sessoes_iniciadas_hoje']} inícios de sessão hoje ({m['pessoas_que_entraram_hoje']} pessoas diferentes)")
    if "contas_total" in m:
        partes.append(f"{m['contas_total']} contas, {m['contas_novas_hoje']} novas hoje")
    return f"{site}: " + "; ".join(partes)


SYS_RESPONDER = ("És o agente {nome} da Sentinela. O Martinho (o dono) fez-te uma pergunta na conversa da app. Responde em "
                 "português de Portugal, curto e claro, sem código, só com base nos DADOS abaixo (são reais e de agora). "
                 "Se os dados não chegam para responder, diz exatamente o que falta. Nunca inventes números.")
