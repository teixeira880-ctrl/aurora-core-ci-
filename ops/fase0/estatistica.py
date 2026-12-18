"""Fase 0 — estatística da decisão: McNemar exato (pares completos), correção de Holm e tamanho de amostra."""
from math import comb, sqrt
from statistics import NormalDist


def mcnemar(acertos_a, acertos_b):
    """Teste de McNemar exato bilateral sobre as MESMAS perguntas. acertos_* = listas de bool alinhadas.
    Devolve dict com b (só A acerta), c (só B acerta), diferença em pontos (B − A) e p."""
    if len(acertos_a) != len(acertos_b): raise ValueError("pares incompletos: as listas têm de ter o mesmo tamanho")
    b = sum(1 for x, y in zip(acertos_a, acertos_b) if x and not y)
    c = sum(1 for x, y in zip(acertos_a, acertos_b) if y and not x)
    n = b + c
    if n == 0: p = 1.0
    else:
        k = min(b, c)
        p = min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)
    N = len(acertos_a)
    return {"n": N, "b": b, "c": c, "dif_pontos": 100.0 * (c - b) / N if N else 0.0, "p": p}


def holm(pvalores, alfa=0.05):
    """Correção de Holm-Bonferroni. pvalores = {nome: p}. Devolve {nome: (p_ajustado, rejeita)}."""
    ordem = sorted(pvalores.items(), key=lambda kv: kv[1]); m = len(ordem); out = {}; maxi = 0.0; parar = False
    for i, (nome, p) in enumerate(ordem):
        aj = min(1.0, max(maxi, (m - i) * p)); maxi = aj
        rej = (not parar) and aj <= alfa
        if not rej: parar = True
        out[nome] = (aj, rej)
    return out


def tamanho_amostra(p_disc=0.30, diferenca=0.10, alfa=0.05, potencia=0.80):
    """Pares necessários no McNemar para detetar `diferenca` (proporção) com `p_disc` de respostas discordantes."""
    z = NormalDist().inv_cdf
    za, zb = z(1 - alfa / 2), z(potencia)
    return int(-(-((za * sqrt(p_disc) + zb * sqrt(p_disc - diferenca ** 2)) ** 2) // diferenca ** 2))


def decisao(acertos_controlo, acertos_candidato, minimo_pontos=10.0, alfa=0.05):
    """Regra de falha da fase 0: o candidato só entra com p < alfa E ganho ≥ minimo_pontos no endpoint primário."""
    r = mcnemar(acertos_controlo, acertos_candidato)
    r["entra"] = r["p"] < alfa and r["dif_pontos"] >= minimo_pontos
    return r
