"""Funções comuns: números de uma entrada da base de conhecimento e verificação de respostas (sem rede, testável)."""
import re

NUM = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?)(?![\d])")
UNID = {"m": 1.0, "cm": 0.01, "mm": 0.001}


def numeros(txt):
    """Valores numéricos de um texto (vírgula ou ponto decimal), como floats."""
    out = set()
    for n in NUM.findall(str(txt or "")):
        try: out.add(round(float(n.replace(",", ".")), 6))
        except ValueError: pass
    return out


def texto_entrada(e):
    partes = [e.get("conceito"), e.get("definicao"), e.get("metodo"), e.get("unidades"), e.get("limitacoes"), e.get("fonte")]
    partes += list(e.get("formulas") or []) + list(e.get("exemplos") or []) + list(e.get("pressupostos") or [])
    return "\n".join(str(p) for p in partes if p)


def equivalentes(valor, unidade):
    """O valor e as conversões m/cm/mm que também contam como certas."""
    v = round(float(str(valor).replace(",", ".")), 6); out = {v}
    u = (unidade or "").strip().lower()
    if u in UNID:
        for u2, f in UNID.items(): out.add(round(v * UNID[u] / f, 6))
    return out


def resposta_certa(resposta, valor, unidade):
    return bool(numeros(resposta) & equivalentes(valor, unidade))


def resposta_fiel(resposta, entrada):
    """Um par de treino só serve se a resposta tiver pelo menos um número da definição e nenhum número inventado."""
    ns = numeros(resposta); defin = numeros(entrada.get("definicao")); todos = numeros(texto_entrada(entrada))
    if defin and not (ns & defin): return False
    return ns <= (todos | {1.0, 2.0, 3.0, 4.0})   # enumerações curtas (1., 2.) são aceites
