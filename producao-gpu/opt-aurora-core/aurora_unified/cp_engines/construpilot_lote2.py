"""Lote 2 de motores do ConstruPilot (teixeira880-ctrl/construpilot.pt @ e33554d), com nomes de parâmetros em português.

Os módulos originais foram copiados sem alterar os cálculos (só os imports passaram a relativos):
structuro_anchorage, structuro_slab2way, structuro_continuous, calculators, roofing, waterproofing,
dtu_plomberie, structuro_ec5, structuro_ec7. Aqui só há adaptadores: nomes de entrada, saída resumida
e remoção dos preços indicativos (a Aurora não apresenta preços como factos).
"""
from __future__ import annotations

from . import calculators, dtu_plomberie, roofing, structuro_anchorage, structuro_continuous, structuro_slab2way, waterproofing

ORIGEM = "ConstruPilot (construpilot.pt @ e33554d)"
RACIO = "rácios de consumo do ConstruPilot — indicativos, a confirmar com a ficha técnica do produto"


def _sem_precos(res):
    """Tira preços e pesquisas de loja; mantém quantidades."""
    out = {"resultados": [{"designacao": r["label"], "quantidade": r["value"], "unidade": r["unit"]} for r in res.get("results", [])
                          if "preço" not in r["label"].lower() and "prix" not in r["label"].lower() and "€" not in str(r.get("unit"))]}
    mats = [{"material": m["name"], "quantidade": m["quantity"], "unidade": m["unit"]} for m in res.get("materials", [])]
    if mats: out["materiais"] = mats
    return out


def amarracao_ec2(diametro_mm, betao_fck=25, aco_fyk=500, aderencia="boa", as_req_cm2=0.0, as_prov_cm2=0.0,
                  percentagem_emendada=50.0):
    r = structuro_anchorage.anchorage(float(diametro_mm), fck=float(betao_fck), fyk=float(aco_fyk),
                                      bond="good" if str(aderencia).lower().startswith(("b", "g")) else "poor",
                                      as_req_cm2=float(as_req_cm2 or 0), as_prov_cm2=float(as_prov_cm2 or 0),
                                      rho1_pct=float(percentagem_emendada))
    keys = ("fbd_mpa", "lb_rqd_mm", "lbd_mm", "lb_min_mm", "lbd_reduced_mm", "alpha6", "l0_mm", "l0_min_mm")
    return {**{k: r[k] for k in keys}, "eta1": r["eta1"], "eta2": r["eta2"],
            "nota": "α1 = α3 = α4 = α5 = 1 (barra reta, sem confinamento); α2 da recobrimento 30 mm", "fonte": r["source"], "origem": ORIGEM}


def laje_duas_direcoes(lx, ly, espessura, g2_kn_m2, q_kn_m2, apoios=None, betao_fck=25.0, aco_fyk=500.0, d_m=None):
    """Laje retangular armada em 2 direções (coeficientes μ, malhas do catálogo francês ST/PAF)."""
    tipo = {"apoiado": "rive", "simplesmente apoiado": "rive", "rive": "rive", "continuo": "continu", "contínuo": "continu",
            "continu": "continu", "livre": "libre", "libre": "libre"}
    edges = None
    if isinstance(apoios, dict):
        edges = {k: tipo.get(str(v).lower(), "rive") for k, v in apoios.items() if k in ("x0", "x1", "y0", "y1")}
    elif isinstance(apoios, str):
        t = tipo.get(apoios.lower(), "rive"); edges = {k: t for k in ("x0", "x1", "y0", "y1")}
    r = structuro_slab2way.design(float(lx), float(ly), float(espessura), float(g2_kn_m2), float(q_kn_m2), edges,
                                  fck=float(betao_fck), fyk=float(aco_fyk), d_m=float(d_m) if d_m else None)
    sp = r["span"]
    return {"p_Ed_kn_m2": r["loads"]["pu"], "g_total_kn_m2": r["loads"]["g_kn_m2"], "rho_lx_ly": r["rho"], "uma_direcao": r["one_way"],
            "M_vao_x_knm_m": sp["x"]["m_knm"], "M_vao_y_knm_m": sp["y"]["m_knm"],
            "As_vao_x_cm2_m": sp["x"]["as_req_cm2_m"], "As_vao_y_cm2_m": sp["y"]["as_req_cm2_m"],
            "malha_x": sp["x"]["mesh"]["label"], "malha_y": sp["y"]["mesh"]["label"],
            "M_apoios_knm_m": {k: v["m_knm"] for k, v in r["supports"].items()}, "As_min_cm2_m": r["as_min_cm2_m"],
            "avisos": r.get("warnings", []), "metodo": r.get("method"),
            "validacao": "reproduz notas de cálculo de um gabinete francês (BET) com desvio < 1 % no vão curto", "origem": ORIGEM}


def viga_continua(vaos, cargas_kn_m, cargas_pontuais=None):
    """Viga contínua (equação dos 3 momentos) sob UM caso de carga: vaos [m], cargas_kn_m por vão (ou um valor para todos).
    cargas_pontuais: lista por vão de [[P_kN, a_m], ...]. Não faz alternância de sobrecargas."""
    vaos = [float(v) for v in (vaos if isinstance(vaos, (list, tuple)) else [vaos])]
    w = cargas_kn_m if isinstance(cargas_kn_m, (list, tuple)) else [cargas_kn_m] * len(vaos)
    if len(w) != len(vaos): raise ValueError("cargas_kn_m deve ter um valor por vão")
    pts = cargas_pontuais or [[] for _ in vaos]
    spans = [{"L": L, "loads": {"udl": float(q), "points": [(float(p), float(a)) for p, a in (pp or [])]}} for L, q, pp in zip(vaos, w, pts)]
    r = structuro_continuous.solve(spans)
    return {"M_apoios_knm": [round(m, 3) for m in r["support_moments_knm"]],
            "M_vao_max_knm": [round(s["m_span_max_knm"], 3) for s in r["spans"]],
            "V_max_knm": [round(s["v_max_kn"], 3) for s in r["spans"]],
            "reacoes_kn": [round(x, 3) for x in r["reactions_kn"]],
            "nota": "um só caso de carga (sem alternância de sobrecargas); EI constante", "origem": ORIGEM}


def alvenaria(area_m2=None, material="bloco", perdas_pct=5.0, reboco=False, comprimento_m=None, altura_m=None, vaos=(),
              bloco_comprimento_cm=None, bloco_altura_cm=None):
    """Blocos/tijolos e argamassa. Área = comprimento × altura − vãos (se dados) ou area_m2.
    Unidades por m² = 1/(comprimento × altura do bloco com junta) se a dimensão modular for dada, senão 10/m² (20×50)."""
    if comprimento_m and altura_m:
        bruta = float(comprimento_m) * float(altura_m)
        desc = sum(float(l) * float(h) * int(n) for l, h, n in (vaos or ()))
        area = bruta - desc
    elif area_m2:
        bruta, desc, area = float(area_m2), 0.0, float(area_m2)
    else:
        raise ValueError("falta a área da parede (ou comprimento e altura)")
    if area <= 0: raise ValueError("área líquida nula ou negativa")
    por_m2 = 10.0
    if bloco_comprimento_cm and bloco_altura_cm:
        por_m2 = 1.0 / (float(bloco_comprimento_cm) / 100 * float(bloco_altura_cm) / 100)
    mat = "brique" if str(material).lower().startswith(("tij", "briq")) else "parpaing"
    r = calculators.masonry(area=area, material=mat, loss_pct=float(perdas_pct), include_render=bool(reboco), blocks_per_m2=por_m2)
    exato = area * por_m2
    return {"area_bruta_m2": round(bruta, 4), "vaos_descontados_m2": round(desc, 4), "area_liquida_m2": round(area, 4),
            "unidades_por_m2": round(por_m2, 4), "blocos_sem_perdas": round(exato, 2), "perdas_pct": float(perdas_pct),
            "blocos_a_encomendar": calculators._ceil(exato * (1 + float(perdas_pct) / 100)),
            **_sem_precos(r), "pressupostos": "argamassa: " + RACIO, "origem": ORIGEM}


def pintura(comprimento_m, largura_m, pe_direito_m, portas=1, janelas=1, demaos=2, incluir_teto=True, rendimento_m2_l=10.0):
    r = calculators.paint(length=float(comprimento_m), width=float(largura_m), height=float(pe_direito_m), doors=int(portas),
                          windows=int(janelas), coats=int(demaos), include_ceiling=bool(incluir_teto), coverage=float(rendimento_m2_l))
    return {**_sem_precos(r), "pressupostos": "porta 2,0 m², janela 1,5 m², margem 7 %%; rendimento %s m²/L (ficha do produto)" % rendimento_m2_l,
            "origem": ORIGEM}


def ladrilho(area_m2, comprimento_cm=60, largura_cm=60, junta_mm=3, assentamento="direito", perdas_pct=None, pecas_por_caixa=6):
    r = calculators.tile(area=float(area_m2), tile_length=float(comprimento_cm), tile_width=float(largura_cm), joint=float(junta_mm),
                         pose="diagonale" if str(assentamento).lower().startswith("diag") else "droite",
                         loss_pct=None if perdas_pct is None else float(perdas_pct), tiles_per_box=int(pecas_por_caixa))
    return {**_sem_precos(r), "pressupostos": "perdas por omissão 8 % (direito) / 12 % (diagonal); " + RACIO, "origem": ORIGEM}


def betao_volume(comprimento_m, largura_m, espessura_cm):
    r = calculators.concrete(length=float(comprimento_m), width=float(largura_m), thickness_cm=float(espessura_cm))
    return {**_sem_precos(r), "pressupostos": "margem 7 %; traço 350 kg cimento/m³ — " + RACIO, "origem": ORIGEM}


def cobertura_inclinada(area_projetada_m2, inclinacao_pct, material="telha_ceramica", cumeeira_ml=0, rincoes_ml=0, lorocas_ml=0,
                        beirados_ml=0, empenas_ml=0):
    mat = {"telha_ceramica": "tuiles_terre_cuite", "telha_betao": "tuiles_beton", "ardosia": "ardoises", "painel_sandwich": "bac_acier"}
    m = next((v for k, v in mat.items() if str(material).lower().replace(" ", "_").startswith(k[:7])), "tuiles_terre_cuite")
    r = roofing.compute(float(area_projetada_m2), float(inclinacao_pct), m,
                        {"faitage_ml": cumeeira_ml, "aretiers_ml": rincoes_ml, "noues_ml": lorocas_ml, "egout_ml": beirados_ml, "rives_ml": empenas_ml})
    itens = [{"designacao": i["designation"], "quantidade": i["qty"], "unidade": i["unit"],
              "a_encomendar": i.get("commandable_qty"), "unidade_encomenda": i.get("commandable_unit")} for i in r.get("items", [])]
    return {"area_inclinada_m2": r.get("surface_rampante_m2") or r.get("s_rampant_m2"), "angulo_graus": r.get("angle_deg"), "itens": itens,
            "pressupostos": RACIO, "origem": ORIGEM}


def impermeabilizacao_terraco(area_m2, perimetro_m, altura_remate_m=0.15, sistema="bicamada"):
    r = waterproofing.compute(float(area_m2), float(perimetro_m), float(altura_remate_m), str(sistema),
                              [{"name": n} for n in ("eif", "pare-vapeur", "isolant", "membrane 1", "membrane 2")], 0.8)
    itens = [{"designacao": i["designation"], "quantidade": i["qty"], "unidade": i["unit"],
              "a_encomendar": i.get("commandable_qty"), "unidade_encomenda": i.get("commandable_unit")} for i in r.get("items", [])]
    return {"itens": itens, "pressupostos": "camadas: primário, barreira pára-vapor, isolamento, 2 membranas; sobreposição 10 %; " + RACIO,
            "origem": ORIGEM}


def canalizacao_dtu(aparelhos, pente=0.01, agua="fria"):
    """França — DTU 60.11: diâmetro de alimentação de um grupo de aparelhos e do coletor de esgoto."""
    pt = {"lava_loica": "evier", "lava-loiça": "evier", "lavatorio": "lavabo", "lavatório": "lavabo", "duche": "douche",
          "banheira": "baignoire", "sanita": "wc", "maquina_roupa": "lave_linge", "maquina_loica": "lave_vaisselle", "bide": "bidet", "bidé": "bidet"}
    kinds = [pt.get(str(a).lower(), str(a).lower()) for a in (aparelhos if isinstance(aparelhos, (list, tuple)) else [aparelhos])]
    desconhecidos = [k for k in kinds if k not in dtu_plomberie.APPAREILS]
    if desconhecidos: raise ValueError("aparelhos desconhecidos: %s" % ", ".join(desconhecidos))
    al = dtu_plomberie.groupe_alimentation(kinds, "q" if str(agua).startswith("f") else "q_ecs")
    col = dtu_plomberie.collecteur(kinds, float(pente))
    return {"alimentacao": {"metodo": al["methode"], "coef_total": al["coef_total"], "d_int_min_mm": al["d_int_min"],
                            "q_provavel_l_s": round(al["q_probable"], 3), "v_calculo_m_s": al["v_calcul"]},
            "coletor": {"q_provavel_l_s": col["q_probable"], "diametro_pvc_ext_mm": col["diametre"], "capacidade_l_s": col["capacite"],
                        "pendente": col["pente"]},
            "jurisdicao": "França (NF DTU 60.11) — em Portugal aplica-se o RGSPPDADAR (DR 23/95)", "origem": ORIGEM}
