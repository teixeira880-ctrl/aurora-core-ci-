"""Medições determinísticas da Aurora (fórmulas explícitas, sem coeficientes inventados).
Nota: os motores de medição do ConstruPilot (backend/engines/metre/*) trabalham sobre plantas DWG/DXF; aqui
trata-se de medições a partir de dimensões escritas no pedido."""
from __future__ import annotations

import math

RHO_ACO = 7850.0   # kg/m³


def _pos(*xs):
    for x in xs:
        if not (isinstance(x, (int, float)) and math.isfinite(x) and x >= 0): raise ValueError("valores inválidos")


def paredes_compartimento(comprimento_m, largura_m, pe_direito_m, vaos=(), incluir_teto=False):
    """Área de paredes de um compartimento retangular: perímetro × pé-direito − vãos [(largura, altura, quantidade)]."""
    _pos(comprimento_m, largura_m, pe_direito_m)
    per = 2 * (comprimento_m + largura_m); bruta = per * pe_direito_m
    linhas = []; total_vaos = 0.0
    for v in vaos:
        if isinstance(v, dict):   # o modelo pode descrever o vão por nomes: {largura, altura, quantidade}
            g = lambda *ks: next((float(x) for k, x in v.items() if x is not None and any(t in k.lower() for t in ks)), None)
            v = [g("larg", "width", "comp"), g("alt", "height"), g("quant", "count", "n", "num")]
            if v[2] is None: v[2] = 1
            if None in v: raise ValueError("vão incompleto")
        l, h, n = (list(v) + [1])[:3]; _pos(l, h, n)
        a = l * h * n; total_vaos += a; linhas.append({"vao": "%g × %g m × %g" % (l, h, n), "area_m2": a})
    out = {"perimetro_m": per, "area_bruta_m2": bruta, "vaos": linhas, "area_vaos_m2": total_vaos,
           "area_liquida_paredes_m2": bruta - total_vaos,
           "formula": "P = 2(c+l) ; A_bruta = P × pé-direito ; A_líquida = A_bruta − Σ(l×h×n) dos vãos"}
    if incluir_teto: out["area_teto_m2"] = comprimento_m * largura_m
    return out


def varoes(quantidade, diametro_mm, comprimento_m, densidade_kg_m3=RHO_ACO):
    """Peso de varões: n × L × π d²/4 × ρ."""
    _pos(quantidade, diametro_mm, comprimento_m, densidade_kg_m3)
    kg_m = math.pi * (diametro_mm / 1000) ** 2 / 4 * densidade_kg_m3
    return {"massa_linear_kg_m": kg_m, "comprimento_total_m": quantidade * comprimento_m,
            "peso_total_kg": kg_m * quantidade * comprimento_m, "formula": "m = n × L × π·d²/4 × ρ"}


def laje(comprimento_m, largura_m, espessura_m):
    _pos(comprimento_m, largura_m, espessura_m)
    return {"volume_betao_m3": comprimento_m * largura_m * espessura_m, "cofragem_fundo_m2": comprimento_m * largura_m,
            "cofragem_bordos_m2": 2 * (comprimento_m + largura_m) * espessura_m,
            "formula": "V = c×l×e ; cofragem fundo = c×l ; bordos = 2(c+l)×e"}


def escavacao(comprimento_m, largura_m, profundidade_m, empolamento_pct=0.0):
    _pos(comprimento_m, largura_m, profundidade_m, empolamento_pct)
    v = comprimento_m * largura_m * profundidade_m
    return {"volume_perfil_m3": v, "volume_empolado_m3": v * (1 + empolamento_pct / 100),
            "formula": "V = c×l×p ; V_transporte = V × (1 + empolamento)"}
