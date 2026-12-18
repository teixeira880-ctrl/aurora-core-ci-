"""Camada profissional do chat (18/12/2026): a Aurora como IA profissional geral, não só de construção.

Para pedidos de chat SEM ferramentas (o ConstruPilot com as suas 120 ferramentas não muda):
1. em português, regra de português de Portugal (termos do Brasil trocados pelos de Portugal);
2. se a pergunta for sobre lei, regulamento, impostos, trabalho, contabilidade, dados pessoais, publicidade ou contratação
   pública, juntam-se os artigos oficiais da base de legislação (kb.py, texto do Diário da República / EUR-Lex), com a regra
   de citar diploma e artigo e de não citar de memória.
Nada aqui calcula nem inventa: só acrescenta contexto e regras de redação. Falhas na base nunca bloqueiam o pedido.
"""
import kb

PT_PT = ("Escreve em português de Portugal (norma europeia), nunca do Brasil: capital próprio (não patrimônio líquido), "
         "equipa (não equipe), ecrã (não tela), ficheiro (não arquivo), registo (não registro), utilizador (não usuário), facto (não fato), "
         "telemóvel (não celular), fatura (não nota fiscal), contabilista certificado (não contador), sociedade por quotas (não limitada). "
         "Usa a lei e as instituições portuguesas (AT, Segurança Social, CNPD, ACT, Diário da República) quando a pergunta for sobre Portugal.")
PROFISSIONAL = ("O teu nome é Aurora. Se te perguntarem o nome, responde «Aurora»; não te apresentes como Qwen, ChatGPT ou outro modelo. "
                "Se perguntarem que modelo usas, diz com verdade que a Aurora usa modelos abertos (como o Qwen) integrados e afinados pela equipa Aurora. "
                "És assistente profissional (construção, indústria, contabilidade, fiscalidade, direito, marketing, gestão, "
                "programação) e também conversa simples. Responde de forma direta: primeiro a resposta (o número, o prazo, o artigo), "
                "depois a explicação curta. Em cálculos mostra a conta e o resultado com unidade. Se não tens a certeza de um valor legal "
                "ou fiscal que muda com os anos, diz qual é o último que conheces e que deve ser confirmado na fonte oficial.")


def _ultimo_texto(msgs):
    for m in reversed(msgs or []):
        if isinstance(m, dict) and m.get("role") == "user":
            c = m.get("content")
            if isinstance(c, str): return c
            if isinstance(c, list):
                return " ".join(p.get("text", "") for p in c if isinstance(p, dict) and p.get("type") == "text")
            return ""
    return ""


def enriquecer(b):
    """Devolve o corpo com uma mensagem de sistema profissional (e excertos oficiais quando houver). Nunca levanta exceções."""
    try:
        msgs = list(b.get("messages") or [])
        txt = _ultimo_texto(msgs)
        if not txt.strip(): return b
        partes = [PROFISSIONAL]
        if kb.lingua(txt) == "pt": partes.append(PT_PT)
        out = {}
        try:
            import orchestrator
            # só quando a pergunta aponta para um diploma concreto (evita juntar um artigo ao acaso a perguntas gerais)
            ctx = orchestrator.kb_context(txt, out) if kb.diploma_of(txt) else ""
            if ctx: partes.append(ctx.strip())
        except Exception:
            pass
        extra = "\n\n".join(partes)
        if msgs and msgs[0].get("role") == "system" and isinstance(msgs[0].get("content"), str):
            msgs[0] = {**msgs[0], "content": msgs[0]["content"] + "\n\n" + extra}   # o sistema do cliente vem primeiro e manda
        else:
            msgs = [{"role": "system", "content": extra}] + msgs
        return {**b, "messages": msgs}
    except Exception:
        return b
