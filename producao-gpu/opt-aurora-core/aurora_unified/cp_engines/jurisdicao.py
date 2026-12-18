"""Jurisdição do pedido: país/região, mapa de normas e pressupostos típicos (ciclo 3, 2026-12-05).

Regras:
- Sem país explícito no pedido → Portugal (NP EN + legislação portuguesa), como até aqui.
- Cada entrada do mapa tem um estado de verificação: "oficial" (lido em fonte oficial nesta auditoria),
  "secundaria" (fonte técnica/académica, não o texto oficial) ou "a confirmar" (conhecimento do modelo, não verificado).
  Só as entradas "oficial"/"secundaria" são apresentadas como factos; "a confirmar" é sempre dito como tal.
- Os fatores de combinação só existem para jurisdições verificadas; nas outras o motor recusa e diz porquê.
- Os pressupostos típicos servem o modo de suposições: são valores a confirmar, nunca dados do projeto.
"""
from __future__ import annotations

import re

EUROCODE_TOKENS = ()                                  # NP/BS/NF/UNE/DIN EN não são marcados como estrangeiros
US_TOKENS = ("ACI", "ASCE", "AISC", "IBC", "ADA", "NFPA", "ANSI", "ASTM")
BR_TOKENS = ("ABNT", "NBR")

EU_TIPICOS = {"betao": "C25/30", "aco_armaduras": "A500", "aco_estrutural": "S275", "categoria": "A"}
US_TIPICOS = {"betao": "f'c = 4000 psi (≈ 28 MPa)", "aco_armaduras": "Grade 60 (fy = 420 MPa)",
              "aco_estrutural": "ASTM A992 (Fy = 345 MPa)"}


def _p(nome, padrao, normas, familia="EN", tokens=EUROCODE_TOKENS, comb=None, tipicos=None, unidades="SI", lingua="pt"):
    return {"nome": nome, "padrao": re.compile(padrao), "normas": normas, "familia": familia, "tokens": tokens,
            "comb": comb, "tipicos": tipicos or (EU_TIPICOS if familia == "EN" else {}), "unidades": unidades, "lingua": lingua}


EN_COMB = {"id": "EN1990_6.10", "elu": [("1,35G + 1,5Q", 1.35, 1.5)],
           "fonte": "EN 1990 §6.4.3.2 expressão (6.10), valores recomendados (Quadro A1.2(B)); confirmar o Anexo Nacional",
           "estado": "oficial (PT, NP EN 1990 Anexo Nacional usa 6.10); restantes países: confirmar AN"}
ASCE_COMB = {"elu": [("1,4D", 1.4, 0.0), ("1,2D + 1,6L", 1.2, 1.6)]}

PROFILES = {
    "PT": _p("Portugal", r"\bportugal\b|\bportugues[ae]?s?\b|\blisboa\b|\bporto\b(?! seguro)",
             {"estruturas": ("NP EN 1990 a 1999 (Eurocódigos) — obrigatórios desde 17-09-2022 (fim da transição RSA/REBAP/REAE)", "oficial"),
              "incendio": ("RJ-SCIE (DL 220/2008) e RT-SCIE (Portaria 1532/2008)", "oficial"),
              "acessibilidade": ("DL 163/2006", "oficial"),
              "edificacao": ("RGEU (DL 38382/51)", "oficial")},
             comb=EN_COMB),
    "ES": _p("Espanha", r"\bespanha\b|\bespana\b|\bspain\b|\bmadrid\b|\bbarcelona\b",
             {"estruturas": ("CTE DB SE (Seguridad Estructural) e Eurocódigos UNE-EN com Anexo Nacional", "secundaria"),
              "sismo": ("NCSR-23 (Norma de Construcción Sismorresistente, notificada à UE)", "oficial"),
              "betao": ("Código Estructural (substituiu a EHE-08) — confirmar", "a confirmar")}, lingua="es"),
    "FR": _p("França", r"\bfranca\b|\bfrance\b|\bparis\b|\blyon\b",
             {"estruturas": ("NF EN 1990–1999 com Anexos Nacionais franceses", "a confirmar"),
              "energia": ("RE2020", "a confirmar"), "execucao": ("DTU (NF DTU)", "a confirmar")}, lingua="fr"),
    "IT": _p("Itália", r"\bitalia\b|\bitaly\b|\broma\b|\bmilao\b|\bmilano\b",
             {"estruturas": ("NTC 2018 (DM 17-01-2018) e Circolare 2019; combinação fundamental pela Tabella 2.6.I (colunas A1/A2)", "oficial")},
             lingua="it"),
    "DE": _p("Alemanha", r"\balemanha\b|\bgermany\b|\bdeutschland\b|\bberlim\b|\bberlin\b",
             {"estruturas": ("DIN EN 1990–1999 com Anexos Nacionais (NA) alemães", "a confirmar")}),
    "UK": _p("Reino Unido", r"\breino unido\b|\binglaterra\b|\bescocia\b|\buk\b|\bunited kingdom\b|\blondres\b|\blondon\b",
             {"estruturas": ("BS EN 1990–1999 com UK National Annex; Building Regulations (Approved Document A) / Escócia: Technical Handbook", "oficial"),
              "combinacoes": ("NA to BS EN 1990: expressões 6.10a e 6.10b, ξ = 0,925, a mais desfavorável", "secundaria")},
             comb={"id": "UK_NA_6.10ab", "elu": "uk", "fonte": "NA to BS EN 1990 (6.10a/6.10b, ξ = 0,925)", "estado": "secundaria"},
             lingua="en"),
    "EU": _p("União Europeia (Eurocódigos)", r"\beurocodigos?\b(?!.*portug)|\buniao europeia\b|\bbelgica\b|\bholanda\b|\bpaises baixos\b|\birlanda\b|\bpolonia\b|\bsuica\b|\bluxemburgo\b|\baustria\b",
             {"estruturas": ("EN 1990–1999 com o Anexo Nacional do país (parâmetros NDP)", "oficial")}, comb=EN_COMB),
    # --- Mundo árabe ---
    "SA": _p("Arábia Saudita", r"\barabia saudita\b|\bsaudi\b|\bksa\b|\briade\b|\briyadh\b|\bjedda?h?\b",
             {"estruturas": ("Saudi Building Code SBC 2018: SBC 301 (cargas, baseado no ASCE 7), SBC 304 (betão, baseado no ACI 318), SBC 306 (aço)", "secundaria")},
             familia="US", tokens=US_TOKENS, comb=dict(ASCE_COMB, id="SBC301_ASCE7", fonte="SBC 301-18 (baseado em ASCE 7) — fatores LRFD", estado="secundaria"),
             tipicos=US_TIPICOS, lingua="ar"),
    "AE": _p("Emirados Árabes Unidos", r"\bemirados\b|\buae\b|\bdubai\b|\babu dhabi\b|\bsharjah\b",
             {"estruturas": ("Dubai Building Code 2021 (Parte E): cargas alinhadas com ASCE 7-16 e betão com ACI 318-19; geotecnia BS EN; Abu Dhabi: ADIBC", "oficial"),
              "incendio": ("UAE Fire and Life Safety Code of Practice", "oficial")},
             familia="US", tokens=US_TOKENS, comb=dict(ASCE_COMB, id="DBC_ASCE7-16", fonte="Dubai Building Code 2021 (ASCE 7-16)", estado="oficial"),
             tipicos=US_TIPICOS, lingua="ar"),
    "QA": _p("Catar", r"\bcatar\b|\bqatar\b|\bdoha\b",
             {"estruturas": ("Qatar Construction Specifications (QCS) e Qatar National Building Code — normas BS/EN e ACI conforme a parte", "a confirmar")},
             familia="mista", tokens=US_TOKENS, lingua="ar"),
    "EG": _p("Egito", r"\begito\b|\begypt\b|\bcairo\b",
             {"estruturas": ("ECP 201 (cargas) e ECP 203 (betão armado)", "secundaria")},
             familia="ECP", comb=dict(ASCE_COMB, id="ECP201_LRFD", fonte="ECP 201 (LRFD): 1,4D ; 1,2D+1,6L — a ECP 203 antiga usava 1,4D+1,6L: confirmar a edição", estado="secundaria"),
             lingua="ar"),
    "MA": _p("Marrocos", r"\bmarrocos\b|\bmorocco\b|\bmaroc\b|\brabat\b|\bcasablanca\b",
             {"sismo": ("RPS 2000, versão 2011 (Decreto 2-02-177, atualizado)", "oficial"),
              "betao": ("BAEL 91 (prática corrente) — confirmar", "a confirmar")}, familia="FR", lingua="fr"),
    "DZ": _p("Argélia", r"\bargelia\b|\balgeria\b|\balgerie\b|\bargel\b",
             {"sismo": ("RPA 99/Versão 2003 e RPA 2024 (DTR B.C 2.48)", "secundaria"),
              "betao": ("CBA 93 / BAEL 91", "secundaria")}, familia="FR", lingua="fr"),
    "TN": _p("Tunísia", r"\btunisia\b|\btunis\b", {"betao": ("BAEL 91 e CCBA 68 (registo OpenQuake)", "secundaria")}, familia="FR", lingua="fr"),
    # --- África ---
    "ZA": _p("África do Sul", r"\bafrica do sul\b|\bsouth africa\b|\bjoanesburgo\b|\bjohannesburg\b|\bcidade do cabo\b|\bcape town\b",
             {"acoes": ("SANS 10160 (2011, partes 1–8; baseada em EN 1990/EN 1991)", "secundaria"),
              "aco": ("SANS 10162-1:2011", "oficial"), "regulamento": ("SANS 10400 (National Building Regulations)", "oficial")},
             familia="SANS", comb={"id": "SANS10160_STR", "elu": [("1,35G", 1.35, 0.0), ("1,2G + 1,6Q", 1.2, 1.6), ("1,35G + 1,0Q", 1.35, 1.0)],
                                   "fonte": "SANS 10160-1:2011 (STR), segundo a calibração publicada", "estado": "secundaria"}, lingua="en"),
    "AO": _p("Angola", r"\bangola\b|\bluanda\b",
             {"estruturas": ("Prática corrente com regulamentação de origem portuguesa (RSA/REBAP) e Eurocódigos — confirmar o diploma em vigor", "a confirmar")}),
    "MZ": _p("Moçambique", r"\bmocambique\b|\bmozambique\b|\bmaputo\b",
             {"estruturas": ("REBAP/RSA (regulamentação portuguesa usada em Moçambique; Portugal abandonou-a em 2022) e transição para Eurocódigos", "secundaria")}),
    "CV": _p("Cabo Verde", r"\bcabo verde\b",
             {"estruturas": ("Regulamentação de origem portuguesa / Eurocódigos — confirmar", "a confirmar")}),
    "NG": _p("Nigéria", r"\bnigeria\b|\blagos\b|\babuja\b",
             {"estruturas": ("National Building Code; prática BS 8110 / Eurocódigos — confirmar", "a confirmar")}, lingua="en"),
    "KE": _p("Quénia", r"\bquenia\b|\bkenya\b|\bnairobi\b",
             {"estruturas": ("Building Code 2024 / Eurocódigos (KS EN) — confirmar", "a confirmar")}, lingua="en"),
    # --- Américas ---
    "US": _p("Estados Unidos", r"\bestados unidos\b|\beua\b|\busa\b|\bunited states\b|\bnova iorque\b|\bnew york\b|\bcalifornia\b|\btexas\b|\bflorida\b",
             {"edificacao": ("IBC 2024 (remete para ASCE 7-22, cap. 2)", "oficial"), "acoes": ("ASCE 7-22", "oficial"),
              "betao": ("ACI 318", "oficial"), "aco": ("AISC 360", "a confirmar"), "acessibilidade": ("ADA Standards (2010)", "a confirmar")},
             familia="US", tokens=US_TOKENS, comb=dict(ASCE_COMB, id="ASCE7-22_2.3", fonte="ASCE 7-22 §2.3.1 (Eq. 2.3-1 e 2.3-2) / ACI 318 Tabela 5.3.1", estado="oficial"),
             tipicos=US_TIPICOS, unidades="imperial", lingua="en"),
    "CA": _p("Canadá", r"\bcanada\b|\btoronto\b|\bmontreal\b|\bvancouver\b|\bquebec\b",
             {"edificacao": ("National Building Code of Canada 2020 (existe edição 2025)", "secundaria"),
              "betao": ("CSA A23.3", "a confirmar"), "aco": ("CSA S16", "a confirmar")},
             familia="CSA", comb={"id": "NBC2020_4.1.3.2", "elu": [("1,4D", 1.4, 0.0), ("1,25D + 1,5L", 1.25, 1.5)],
                                  "fonte": "NBC 2020 Tabela 4.1.3.2-A (casos 1 e 2)", "estado": "secundaria"}, lingua="en"),
    "MX": _p("México", r"\bmexico\b|\bcdmx\b|\bguadalajara\b|\bmonterrey\b",
             {"acoes": ("NTC Criterios y Acciones (CDMX, publicada 06-11-2023); desde a NTC-2017 os fatores de carga são variáveis", "oficial")},
             familia="NTC", lingua="es"),
    "BR": _p("Brasil", r"\bbrasil\b|\bbrazil\b|\bsao paulo\b|\brio de janeiro\b|\bbrasilia\b",
             {"acoes": ("ABNT NBR 8681 (ações e segurança) e NBR 6120 (cargas)", "secundaria"), "betao": ("ABNT NBR 6118 (edição 2023; confirmar a mais recente)", "secundaria"),
              "aco": ("ABNT NBR 8800", "secundaria"), "acessibilidade": ("ABNT NBR 9050", "a confirmar")},
             familia="NBR", tokens=BR_TOKENS),
    "AR": _p("Argentina", r"\bargentina\b|\bbuenos aires\b", {"estruturas": ("Regulamentos CIRSOC (201 betão, 301 aço, 101 cargas)", "a confirmar")}, lingua="es"),
    "CL": _p("Chile", r"\bchile\b|\bsantiago do chile\b|\bsantiago de chile\b", {"sismo": ("NCh 433", "a confirmar"), "betao": ("NCh 430 (remete para ACI 318)", "a confirmar")},
             tokens=US_TOKENS, lingua="es"),
    "CO": _p("Colômbia", r"\bcolombia\b|\bbogota\b|\bmedellin\b",
             {"estruturas": ("NSR-10 (Reglamento Colombiano de Construcción Sismo Resistente, Decreto 926/2010)", "oficial")},
             familia="NSR", tokens=US_TOKENS, comb=dict(ASCE_COMB, id="NSR10_B.2.4.2", fonte="NSR-10 §B.2.4.2: 1,4(D+F) ; 1,2(D+F+T)+1,6(L+H)+0,5Lr", estado="secundaria"),
             lingua="es"),
    "PE": _p("Peru", r"\bperu\b", {"betao": ("Norma E.060 Concreto Armado (2009; proposta de revisão 2019)", "oficial"),
                                          "sismo": ("Norma E.030", "a confirmar")}, tokens=US_TOKENS, lingua="es"),
}


def detect(text_normalized):
    """Devolve o código do país citado no pedido (o primeiro na ordem do texto) ou None."""
    best = None
    for code, p in PROFILES.items():
        m = p["padrao"].search(text_normalized or "")
        if m and (best is None or m.start() < best[0]): best = (m.start(), code)
    return best[1] if best else None


def allowed_tokens(code):
    return PROFILES[code]["tokens"] if code in PROFILES else ()


def system_block(code):
    """Instruções de jurisdição para o prompt; None = Portugal por omissão (comportamento anterior)."""
    if not code or code == "PT": return None
    p = PROFILES[code]
    linhas = ["- %s: %s%s" % (k, v, "" if est != "a confirmar" else " [NÃO verificado — dizer 'a confirmar']")
              for k, (v, est) in p["normas"].items()]
    tip = p["tipicos"]
    tipl = (" Pressupostos típicos admissíveis se faltarem: " + "; ".join("%s %s" % (k, v) for k, v in tip.items()) + ".") if tip else ""
    return ("JURISDIÇÃO DO PEDIDO: %s. Aplica a regulamentação deste país, não a portuguesa. Mapa de normas (com estado de verificação):\n%s\n"
            "Não cites números de artigos ou valores destas normas que não estejam aqui ou no pedido; quando não tens o valor verificado, diz que "
            "deve ser confirmado na norma do país.%s" % (p["nome"], "\n".join(linhas), tipl))


def combinacoes_pais(g, q, pais="PT", psi0=None):
    """ELU para G e Q com os fatores verificados da jurisdição; recusa países sem fatores verificados."""
    code = str(pais).upper()
    if code not in PROFILES: raise ValueError("país desconhecido: %s" % pais)
    p = PROFILES[code]; c = p["comb"]
    if not c:
        raise ValueError("fatores de combinação de %s não verificados nesta versão: confirmar na norma do país (%s)"
                         % (p["nome"], "; ".join(v for v, _ in p["normas"].values())))
    g, q = float(g), float(q)
    if c["elu"] == "uk":
        p0 = 0.7 if psi0 is None else float(psi0)
        rows = [("6.10a: 1,35G + 1,5·ψ0·Q", 1.35 * g + 1.5 * p0 * q), ("6.10b: 0,925·1,35G + 1,5Q", 0.925 * 1.35 * g + 1.5 * q)]
    else:
        rows = [(f, a * g + b * q) for f, a, b in c["elu"]]
    gov = max(rows, key=lambda r: r[1])
    out = {"pais": p["nome"], "combinacoes": {f: round(v, 4) for f, v in rows}, "ELU_condicionante": gov[1],
           "combinacao_condicionante": gov[0], "fonte": c["fonte"], "estado_verificacao": c["estado"]}
    if c["elu"] == "uk": out["psi0"] = p0
    return out


# Conversões exatas (definições NIST / SI)
LBF_N = 4.4482216152605; FT_M = 0.3048; IN_M = 0.0254
CONV = {
    ("psf", "kn/m2"): LBF_N / FT_M ** 2 / 1000, ("psi", "mpa"): LBF_N / IN_M ** 2 / 1e6, ("ksi", "mpa"): LBF_N * 1000 / IN_M ** 2 / 1e6,
    ("psi", "kpa"): LBF_N / IN_M ** 2 / 1000, ("ft", "m"): FT_M, ("in", "mm"): 25.4, ("kip", "kn"): LBF_N, ("lbf", "n"): LBF_N,
    ("kip-ft", "kn.m"): LBF_N * FT_M, ("plf", "kn/m"): LBF_N / FT_M / 1000, ("klf", "kn/m"): LBF_N / FT_M,
    ("pcf", "kn/m3"): LBF_N / FT_M ** 3 / 1000, ("ft2", "m2"): FT_M ** 2, ("in2", "mm2"): 645.16, ("ft3", "m3"): FT_M ** 3,
    ("mph", "m/s"): 0.44704, ("yd3", "m3"): 0.9144 ** 3, ("lb", "kg"): 0.45359237, ("f", "c"): None,
}
_UNIT_ALIASES = {"kn/m²": "kn/m2", "kpa": "kpa", "n/mm2": "mpa", "n/mm²": "mpa", "kn·m": "kn.m", "knm": "kn.m", "kip·ft": "kip-ft",
                 "kip.ft": "kip-ft", "lb/ft2": "psf", "lb/ft²": "psf", "lb/ft": "plf", "lb/ft3": "pcf", "kips": "kip", "feet": "ft",
                 "foot": "ft", "inch": "in", "inches": "in", "pol": "in", "pés": "ft", "pes": "ft", "°f": "f", "°c": "c", "m²": "m2", "m³": "m3",
                 "kn/m³": "kn/m3", "sq ft": "ft2", "ft²": "ft2", "in²": "in2", "ft³": "ft3", "yd³": "yd3", "lbs": "lb"}


def _u(s):
    s = str(s).strip().lower(); return _UNIT_ALIASES.get(s, s)


def conversao_unidades(valor, de, para):
    """Conversão imperial ↔ SI com fatores exatos (1 ft = 0,3048 m; 1 lbf = 4,4482216152605 N)."""
    a, b = _u(de), _u(para); v = float(valor)
    if (a, b) == ("kpa", "kn/m2") or (a, b) == ("kn/m2", "kpa"): return {"valor": v, "unidade": para, "fator": 1.0}
    if (a, b) == ("f", "c"): return {"valor": (v - 32) * 5 / 9, "unidade": "°C", "formula": "(°F − 32)·5/9"}
    if (a, b) == ("c", "f"): return {"valor": v * 9 / 5 + 32, "unidade": "°F", "formula": "°C·9/5 + 32"}
    if (a, b) in CONV and CONV[(a, b)]: f = CONV[(a, b)]
    elif (b, a) in CONV and CONV[(b, a)]: f = 1 / CONV[(b, a)]
    else: raise ValueError("conversão não suportada: %s → %s" % (de, para))
    return {"valor": v * f, "unidade": para, "fator": f, "fonte": "definições exatas: 1 ft = 0,3048 m; 1 in = 25,4 mm; 1 lbf = 4,4482216152605 N"}


# Sobrecargas típicas para o modo de suposições (sempre declaradas "a confirmar"):
#  EUA (IBC 2024 Tab. 1607.1 / ASCE 7 Tab. 4.3-1): escritórios 50 psf; habitação uni/bifamiliar 40 psf.
#  EN 1991-1-1: categoria A 2,0 kN/m², categoria B 3,0 kN/m² (valores de Anexos Nacionais publicados; AN português a confirmar).
Q_TIPICA = {"EN": {"habitacao": (2.0, "EN 1991-1-1 categoria A (a confirmar no Anexo Nacional)"),
                   "escritorio": (3.0, "EN 1991-1-1 categoria B (a confirmar no Anexo Nacional)")},
            "US": {"habitacao": (40 * 0.0478802589803, "IBC 2024 Tab. 1607.1 / ASCE 7: 40 psf, habitação uni/bifamiliar"),
                   "escritorio": (50 * 0.0478802589803, "IBC 2024 Tab. 1607.1 / ASCE 7: 50 psf, escritórios")}}


def q_tipica(code, uso, imperial=False):
    fam = PROFILES.get(code or "PT", {}).get("familia")
    fam = "EN" if fam == "EN" else ("US" if fam in ("US", "NSR", "ECP") else None)
    if not fam or uso not in Q_TIPICA[fam]: return None
    v, src = Q_TIPICA[fam][uso]
    if imperial: v = round(v / 0.0478802589803)   # psf
    return v, src


def viga_calculo(vao, g, q=None, largura_influencia=None, pais="PT", apoio="simplesmente_apoiada", imperial=False,
                 g_por_area=True, q_por_area=True):
    """Momento e esforço transverso de CÁLCULO com os fatores do país: w_d = máx das combinações; M = wL²/8 (apoiada) ou wL²/2 (consola).
    g, q por m² (ou psf) se houver largura de influência; senão por metro (ou klf). Imperial: vão em ft, M em kip-ft."""
    code = str(pais).upper(); p = PROFILES.get(code)
    if not p or not p["comb"]: raise ValueError("fatores de combinação de %s não verificados nesta versão" % (p["nome"] if p else pais))
    q = float(q or 0); g = float(g); L = float(vao)
    b = float(largura_influencia or 0)
    if (g_por_area or q_por_area) and not b: raise ValueError("carga por área sem largura de influência")
    k = (1 / 1000 if imperial else 1)                    # psf·ft = plf → klf
    if g_por_area: g = g * b * k
    if q_por_area: q = q * b * k
    c = p["comb"]
    rows = ([("6.10a", 1.35 * g + 1.5 * 0.7 * q), ("6.10b", 0.925 * 1.35 * g + 1.5 * q)] if c["elu"] == "uk"
            else [(f, a * g + bq * q) for f, a, bq in c["elu"]])
    comb, w = max(rows, key=lambda r: r[1])
    cons = str(apoio).startswith("cons")
    M = w * L * L / (2 if cons else 8); V = w * L / (1 if cons else 2)
    u = ("klf", "kip-ft", "kips") if imperial else ("kN/m", "kN·m", "kN")
    return {"pais": p["nome"], "g_linear": g, "q_linear": q, "carga_calculo_w": w, "combinacao": comb,
            "M_calculo": M, "V_calculo": V, "unidades": "w em %s; M em %s; V em %s" % u,
            "formula": ("M = w·L²/2 ; V = w·L" if cons else "M = w·L²/8 ; V = w·L/2") + " ; w = combinação condicionante",
            "fonte": c["fonte"], "estado_verificacao": c["estado"]}
