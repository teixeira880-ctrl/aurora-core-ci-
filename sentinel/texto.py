"""Tudo o que os agentes dizem na conversa fixa, em português simples (sem código), e a leitura das ordens do Martinho."""
from __future__ import annotations

import re

NOMES = {"construpilot": "ConstruPilot", "aurora": "Aurora"}
PREFIXO = {"construpilot": "C", "aurora": "A"}
SERVICOS = {"aurora-core": "o cérebro da Aurora", "aurora-gateway": "a porta de entrada da Aurora", "aurora-worker": "o trabalhador da Aurora",
            "ollama": "o motor dos modelos da Aurora", "aurora-img": "o gerador de imagens", "aurora-video": "o gerador de vídeos",
            "aurora-visao": "a visão da Aurora", "aurora-vozid": "a voz da Aurora"}


def site(t: str) -> str:
    return {"pt": "construpilot.pt", "fr": "construpilot.fr"}.get(t, t or "")


def ref(role: str, iid: int) -> str:
    return f"{PREFIXO[role]}{iid}"


def problema(f) -> str:
    """O que se passa, dito como uma pessoa diria."""
    s, fam = site(f.target), f.family
    if fam == "http_health":
        return f"o site {s} não está a responder bem" if f.system == "construpilot" else "a Aurora não está a responder"
    if fam == "lento":
        ms = re.search(r"(\d+) ms", f.summary)
        return f"o site {s} está lento" + (f" (demorou {int(ms.group(1)) / 1000:.1f} s a responder)" if ms else "")
    if fam == "container":
        return f"o servidor do site {s} está parado ou a reiniciar sem parar"
    if fam == "disco":
        gb = re.search(r"(\d+) GB", f.summary)
        onde = "da GPU da Aurora" if f.system == "aurora" else "do servidor do ConstruPilot"
        return f"o disco {onde} está quase cheio" + (f" (só {gb.group(1)} GB livres)" if gb else "")
    if fam == "traceback":
        tipo = re.search(r"(\w+(?:Error|Exception))", f.summary)
        fich = re.findall(r'File "[^"]*/([^/"]+\.py)"', f.detail)
        onde = f" no ficheiro {fich[-1]}" if fich else ""
        quem = f"no site {s}" if f.target in ("pt", "fr") else "na Aurora"
        return f"apareceu um erro no programa {quem}{onde}" + (f" ({tipo.group(1)})" if tipo else "")
    if fam == "bancada":
        return f"a bancada de testes encontrou funcionalidades do {s} que deixaram de funcionar"
    if fam == "servico":
        return f"{SERVICOS.get(f.target, 'um serviço da Aurora')} parou"
    if fam == "modelos":
        return "a Aurora não tem nenhum modelo carregado"
    if fam == "gpu_mem":
        return "a memória da GPU da Aurora está quase cheia"
    if fam == "porteiro":
        return "o porteiro da Aurora (o endereço fixo da app) não responde"
    if fam == "noturno":
        return "o treino noturno da Aurora terminou com erro (a versão em produção ficou intacta)"
    if fam == "agente_par":
        return f.summary
    return f.summary


def acao(a: str, alvo: str = "") -> str:
    s = site(alvo)
    if a.startswith("restart_unit:"):
        return "reiniciar " + SERVICOS.get(a.split(":", 1)[1], "o serviço")
    return {"restart_backend": f"reiniciar o servidor do site {s}", "rollback_backend": f"voltar à versão anterior do site {s}",
            "prune_docker": "limpar ficheiros temporários do servidor para libertar espaço",
            "reload_models": "recarregar os modelos da Aurora", "unload_idle_models": "libertar memória da GPU (tirar modelos parados)",
            "clean_scratch": "limpar ficheiros temporários da GPU", "failover_gpu": "passar a Aurora para a GPU de reserva",
            "code_fix": "corrigir o código", "restart_peer": "reiniciar o outro agente"}.get(a, a)


def porque(stats: dict | None, por: str, diag: str) -> str:
    ok, ko = (stats or {}).get("ok", 0), (stats or {}).get("ko", 0)
    if ok and not ko:
        base = "já resolveu este problema " + ("da outra vez" if ok == 1 else f"as {ok} vezes que a usei")
    elif ok:
        base = f"já resolveu este problema {ok} de {ok + ko} vezes"
    elif ko:
        base = "é a opção que resta, embora " + ("da outra vez não tenha resolvido" if ko == 1 else f"não tenha resolvido nas {ko} vezes anteriores")
    else:
        base = "é a solução mais segura e fácil de desfazer"
    if por == "aurora" and diag:
        return f"{base}. A minha leitura: {diag.rstrip('.')}"
    return base


# ------------------------------------------------------------------ ordens do Martinho
REF = re.compile(r"\b([CA])\s?#?(\d+)\b", re.I)
PALAVRAS = {
    "pausa": r"\b(pára|p[aá]ra tudo|pausa|stop|espera|arr[eê]te|det[eé]n)\b|^\s*para\s*[.!]*\s*$",
    "retoma": r"\b(continua|retoma|recome[cç]a|reprend|sigue)\b",
    "aprova": r"\b(aprova|aprovo|aceito|aceita|valida|est[aá] bem|ok|sim)\b",
    "recusa": r"\b(recusa|rejeita|n[aã]o aprovo|refuse)\b",
    "nunca": r"\b(nunca|jamais|n[aã]o voltes)\b",
    "errado": r"\b(n[aã]o|errad[oa]|mal|incorrect|faux)\b",
}
VERBOS = [  # pedido explícito de uma ação → nome interno
    (r"reinici|restart|red[eé]marr", "restart"), (r"vers[aã]o anterior|volta atr[aá]s|rollback|desfaz", "rollback_backend"),
    (r"limpa|liberta (o )?disco", "limpar"), (r"recarrega", "reload_models"), (r"liberta (a )?mem", "unload_idle_models"),
    (r"reserva|outra gpu|failover", "failover_gpu"), (r"\bcorrig(e|em|ir|ires)\b|\bresolv(e|am|er|eres)\b|\bconsert(a|em|ar)\b|\brepar(a|em|ar)\b|"
                                                     r"\bprogram(a|em|ar)\b|faz (um|uma) (patch|corre)|\bcorriger\b|\br[eé]sou(s|dre)\b", "code_fix"),
]


def ler_ordem(texto: str) -> dict:
    """{'ref': ('C', 12) | None, 'alvo': construpilot|aurora|None, 'intencao': ..., 'acao': ... }"""
    t = texto.strip()
    low = t.lower()
    m = REF.search(t)
    r = (m.group(1).upper(), int(m.group(2))) if m else None
    alvo = {"C": "construpilot", "A": "aurora"}[r[0]] if r else (
        "aurora" if re.search(r"\baurora\b|\bgpu\b|modelo", low) else
        "construpilot" if re.search(r"construpilot|\bsite\b|\.pt\b|\.fr\b", low) else None)
    acao_pedida = next((a for pat, a in VERBOS if re.search(pat, low)), None)
    if acao_pedida == "code_fix" and t.rstrip().endswith("?"):
        acao_pedida = None                  # «já resolveste o C6?» é uma pergunta, não uma ordem
    for k in ("pausa", "retoma", "recusa", "aprova", "nunca"):
        if re.search(PALAVRAS[k], low) and (k in ("pausa", "retoma") or r):
            if k == "aprova" and acao_pedida:
                break
            return {"ref": r, "alvo": alvo, "intencao": k, "acao": acao_pedida, "texto": t}
    if acao_pedida:
        return {"ref": r, "alvo": alvo, "intencao": "fazer", "acao": acao_pedida, "texto": t}
    if r and re.search(PALAVRAS["errado"], low):
        return {"ref": r, "alvo": alvo, "intencao": "errado", "acao": None, "texto": t}
    return {"ref": r, "alvo": alvo, "intencao": "nota", "acao": None, "texto": t}


def resolver_acao(pedida: str, permitidas: list[str], alvo: str) -> str | None:
    """Traduz o verbo do Martinho para uma ação permitida neste incidente."""
    if pedida in permitidas:
        return pedida
    if pedida == "restart":
        return next((a for a in permitidas if a.startswith("restart")), "restart_backend" if alvo in ("pt", "fr") else None)
    if pedida == "limpar":
        return next((a for a in permitidas if a in ("prune_docker", "clean_scratch")), None)
    return None
