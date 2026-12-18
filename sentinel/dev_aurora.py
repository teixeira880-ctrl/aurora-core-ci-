"""Agente «Aurora Dev»: avalia e treina a Aurora 24/24h, só com exemplos VERIFICADOS.

Gera problemas de construção (PT e FR) cuja resposta certa é calculada aqui, ao cêntimo (paredes, betão, blocos,
tinta, cerâmico, orçamento com IVA/TVA, escadas, telhados). Pergunta à Aurora, compara os números, e para cada tipo em
que ela falha prepara exemplos resolvidos passo a passo, com a resposta exata, para o treino noturno.

Os exemplos vão para /var/lib/aurora/data/aprendizagem_auto/ na GPU — uma pasta própria. O ciclo noturno só os usa
depois de incluído de forma explícita (a pasta «destilacao» nunca é tocada: o ciclo usa-a para a regressão).
Só trabalha com a GPU já ligada e fora do treino noturno: nunca a liga, nunca a disputa ao treino.
"""
from __future__ import annotations

import json
import math
import random
import re
import time

import httpx


def _n(x: float, casas: int = 2) -> str:
    s = f"{x:,.{casas}f}".replace(",", " ").replace(".", ",")
    return s[:-3] if casas and s.endswith(",00") else s


def problema(tipo: str, rng: random.Random, lingua: str = "pt") -> dict:
    """{'tipo','lingua','pergunta','resposta','valor'} — 'valor' é o número que a resposta tem de conter."""
    pt = lingua == "pt"
    if tipo == "paredes":
        n, c, a = rng.randint(1, 8), rng.randint(20, 90) / 10, rng.randint(48, 66) * 0.05
        jn, jl, ja = rng.randint(0, 4), rng.choice([0.6, 0.8, 1.0, 1.2, 1.4, 1.6]), rng.choice([0.9, 1.0, 1.1, 1.2, 1.4])
        bruto, vaos = n * c * a, jn * jl * ja
        v = round(bruto - vaos, 2)
        q = (f"Tenho {n} paredes de {_n(c)} m por {_n(a)} m de altura e {jn} janelas de {_n(jl)} × {_n(ja)} m. Quantos m² de parede "
             f"tenho para revestir?" if pt else
             f"J'ai {n} murs de {_n(c)} m sur {_n(a)} m de haut et {jn} fenêtres de {_n(jl)} × {_n(ja)} m. Combien de m² de mur à revêtir ?")
        r = (f"Área bruta: {n} × {_n(c)} × {_n(a)} = {_n(bruto)} m². Vãos: {jn} × {_n(jl)} × {_n(ja)} = {_n(vaos)} m². "
             f"Área a revestir: {_n(bruto)} − {_n(vaos)} = {_n(v)} m²." if pt else
             f"Surface brute : {n} × {_n(c)} × {_n(a)} = {_n(bruto)} m². Ouvertures : {jn} × {_n(jl)} × {_n(ja)} = {_n(vaos)} m². "
             f"Surface à revêtir : {_n(bruto)} − {_n(vaos)} = {_n(v)} m².")
    elif tipo == "betao":
        L, W, e, p = rng.randint(30, 250) / 10, rng.randint(25, 120) / 10, rng.choice([0.10, 0.12, 0.15, 0.18, 0.20, 0.22, 0.25, 0.30]), rng.choice([2, 3, 5, 8])
        vol = L * W * e
        v = round(vol * (1 + p / 100), 2)
        q = (f"Uma laje de {_n(L)} m × {_n(W)} m com {_n(e * 100, 0)} cm de espessura. Quantos m³ de betão devo encomendar com {p}% de "
             f"perdas?" if pt else
             f"Une dalle de {_n(L)} m × {_n(W)} m de {_n(e * 100, 0)} cm d'épaisseur. Combien de m³ de béton commander avec {p} % de pertes ?")
        r = (f"Volume: {_n(L)} × {_n(W)} × {_n(e)} = {_n(vol, 3)} m³. Com {p}% de perdas: {_n(vol, 3)} × {_n(1 + p / 100)} = {_n(v)} m³."
             if pt else
             f"Volume : {_n(L)} × {_n(W)} × {_n(e)} = {_n(vol, 3)} m³. Avec {p} % de pertes : {_n(v)} m³.")
    elif tipo == "blocos":
        A, por_m2, p = rng.randint(80, 2000) / 10, 12.5, rng.choice([3, 5, 8, 10])
        nb = A * por_m2
        f = 1 + p / 100
        v = math.ceil(round(nb * f, 6))
        q = (f"Vou fazer {_n(A)} m² de parede em bloco de 50×20 cm (12,5 blocos por m²). Quantos blocos compro com {p}% de perdas?" if pt else
             f"Je monte {_n(A)} m² de mur en parpaings 50×20 (12,5 blocs par m²). Combien de blocs acheter avec {p} % de casse ?")
        r = (f"{_n(A)} × 12,5 = {_n(nb)} blocos; com {p}% de perdas: {_n(nb)} × {_n(f)} = {_n(nb * f)} → arredondar para cima: {v} blocos."
             if pt else f"{_n(A)} × 12,5 = {_n(nb)} blocs ; avec {p} % : {_n(nb * f)} → arrondi au-dessus : {v} blocs.")
    elif tipo == "tinta":
        A, dem, rend = rng.randint(15, 450), rng.choice([1, 2, 2, 3]), rng.choice([8, 9, 10, 11, 12, 14])
        v = round(A * dem / rend, 2)
        q = (f"Quantos litros de tinta preciso para {_n(A)} m² a {dem} demãos, com rendimento de {rend} m² por litro?" if pt else
             f"Combien de litres de peinture pour {_n(A)} m² en {dem} couches, rendement {rend} m² par litre ?")
        r = (f"{_n(A)} × {dem} ÷ {rend} = {_n(v)} litros." if pt else f"{_n(A)} × {dem} ÷ {rend} = {_n(v)} litres.")
    elif tipo == "ceramico":
        L, W, p = rng.randint(20, 90) / 10, rng.randint(15, 60) / 10, rng.choice([5, 8, 10, 12, 15])
        a = L * W
        f = 1 + p / 100
        v = round(a * f, 2)
        q = (f"Uma cozinha de {_n(L)} m × {_n(W)} m. Quantos m² de cerâmico compro com {p}% de perdas?" if pt else
             f"Une cuisine de {_n(L)} m × {_n(W)} m. Combien de m² de carrelage avec {p} % de chutes ?")
        r = (f"Área: {_n(L)} × {_n(W)} = {_n(a, 3)} m²; com {p}%: {_n(a, 3)} × {_n(f)} = {_n(v)} m²." if pt else
             f"Surface : {_n(L)} × {_n(W)} = {_n(a, 3)} m² ; avec {p} % : {_n(v)} m².")
    elif tipo == "orcamento":
        qtd, pu = rng.randint(10, 1000) / 2, rng.randint(450, 9500) / 100
        iva = 23 if pt else 20
        base = qtd * pu
        v = round(base * (1 + iva / 100), 2)
        q = (f"Orçamento: {_n(qtd)} m² a {_n(pu)} €/m². Qual o total com IVA a {iva}%?" if pt else
             f"Devis : {_n(qtd)} m² à {_n(pu)} €/m². Quel est le total TTC avec TVA à {iva} % ?")
        r = (f"Sem IVA: {_n(qtd)} × {_n(pu)} = {_n(base)} €. IVA {iva}%: {_n(base * iva / 100)} €. Total: {_n(v)} €." if pt else
             f"HT : {_n(qtd)} × {_n(pu)} = {_n(base)} €. TVA {iva} % : {_n(base * iva / 100)} €. TTC : {_n(v)} €.")
    elif tipo == "escada":
        H, emax = rng.randint(240, 400) / 100, rng.choice([17, 17.5, 18, 18.5, 19])
        n = math.ceil(round(H * 100 / emax, 6))
        v = n
        esp = H * 100 / n
        q = (f"Uma escada vence {_n(H)} m de altura e cada espelho pode ter no máximo {_n(emax)} cm. Quantos degraus (espelhos) são precisos e "
             f"com que altura cada um?" if pt else
             f"Un escalier franchit {_n(H)} m, chaque contremarche fait au maximum {_n(emax)} cm. Combien de marches et quelle hauteur chacune ?")
        r = (f"{_n(H * 100, 0)} ÷ {_n(emax)} = {_n(H * 100 / emax)} → {n} espelhos; altura de cada um: {_n(H * 100, 0)} ÷ {n} = {_n(esp)} cm."
             if pt else f"{_n(H * 100, 0)} ÷ {_n(emax)} = {_n(H * 100 / emax)} → {n} contremarches de {_n(esp)} cm.")
    else:  # telhado
        pct, d = rng.randint(8, 60), rng.randint(20, 120) / 10
        v = round(d * pct / 100, 2)
        q = (f"Um telhado com {pct}% de inclinação e {_n(d)} m de vão horizontal. Quanto sobe na vertical?" if pt else
             f"Une toiture à {pct} % de pente sur {_n(d)} m horizontaux. Quelle hauteur gagne-t-elle ?")
        r = (f"{_n(d)} × {pct}% = {_n(v)} m." if pt else f"{_n(d)} × {pct} % = {_n(v)} m.")
    return {"tipo": tipo, "lingua": lingua, "pergunta": q, "resposta": r, "valor": v}


TIPOS = ["paredes", "betao", "blocos", "tinta", "ceramico", "orcamento", "escada", "telhado"]
NOME_TIPO = {"paredes": "áreas de paredes", "betao": "volume de betão", "blocos": "contagem de blocos", "tinta": "litros de tinta",
             "ceramico": "cerâmico com perdas", "orcamento": "orçamento com IVA/TVA", "escada": "cálculo de escadas",
             "telhado": "inclinação de telhados"}


def numeros(txt: str) -> list[float]:
    out = []
    for m in re.findall(r"\d[\d\s.]*(?:,\d+)?|\d+(?:\.\d+)?", txt):
        s = m.strip().replace(" ", "")
        if "," in s:
            s = s.replace(".", "").replace(",", ".")
        elif s.count(".") > 1:
            s = s.replace(".", "")
        try:
            out.append(float(s))
        except ValueError:
            pass
    return out


def acertou(txt: str, valor: float) -> bool:
    tol = max(0.01, abs(valor) * 0.005)
    return any(abs(x - valor) <= tol for x in numeros(txt))


def resposta_final_correta(txt: str, valor: float) -> bool:
    """Strict evaluation protocol: a single final numeric answer, no extra claims."""
    m = re.fullmatch(r"\s*FINAL:\s*([+-]?\d+(?:[.,]\d+)?)\s*", txt)
    if not m:
        return False
    got = float(m.group(1).replace(",", "."))
    return math.isfinite(got) and abs(got - valor) < 0.005000001


async def avaliar(base: str, key: str, modelo: str, probs: list[dict]) -> list[dict]:
    res = []
    async with httpx.AsyncClient(timeout=180) as c:
        for p in probs:
            t = time.time()
            try:
                r = await c.post(base.rstrip("/").removesuffix("/v1") + "/v1/chat/completions", headers={"Authorization": "Bearer " + key},
                                 json={"model": modelo, "temperature": 0.1, "max_tokens": 600,
                                       "messages": [{"role": "user", "content": p["pergunta"] + "\nReturn only FINAL: followed by the requested primary numeric result (for stairs, the number of risers)."}]})
                txt = re.sub(r"<think>.*?</think>", "", r.json()["choices"][0]["message"]["content"], flags=re.S) if r.status_code == 200 else ""
                res.append(dict(p, ok=r.status_code == 200 and resposta_final_correta(txt, p["valor"]), s=r.status_code, t=round(time.time() - t, 1)))
            except (httpx.HTTPError, KeyError, ValueError, IndexError):
                res.append(dict(p, ok=False, s=599, t=round(time.time() - t, 1)))
    return res


def exemplos_treino(tipo: str, n: int, semente: int) -> list[dict]:
    rng = random.Random(semente)
    out = []
    for i in range(n):
        p = problema(tipo, rng, "pt" if i % 3 else "fr")
        out.append({"messages": [{"role": "user", "content": p["pergunta"]}, {"role": "assistant", "content": p["resposta"]}],
                    "fonte": "aurora-dev", "verificado": True, "tipo": tipo})
    return out
