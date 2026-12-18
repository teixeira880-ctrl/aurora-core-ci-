"""Motores de cálculo determinísticos integrados na Aurora.

Proveniência (código copiado do ConstruPilot, teixeira880-ctrl/construpilot.pt @ e33554d0661e, backend/engines/):
  structuro_ec2.py      sha256 750bc2bf… (sem alterações)              — NP EN 1992-1-1: armaduras de secção retangular
  structuro_ec3.py      sha256 106c1143… (só imports relativos)         — NP EN 1993-1-1: verificação de perfis
  structuro_profiles.py sha256 8cc708af… (sem alterações)              — perfis IPE/HEA/HEB/UPN (EN 10365)
  structuro_check.py    sha256 83c16245… (sem alterações)
  beam.py               ← structuro_calc.py (sha256 5197c0d1…) linhas 273-367, sem alterações + funções Aurora
Da Aurora: medicoes.py, materiais() e a interface run() abaixo.
Nenhum destes motores valida a segurança: resultados para verificação por engenheiro.
"""
from __future__ import annotations

import inspect
import math
import re

from . import beam, construpilot_lote2 as cp2, jurisdicao, medicoes, structuro_ec2 as ec2, structuro_ec3 as ec3, structuro_profiles as profiles

ACO_ARMADURAS = {"A400": 400, "A500": 500, "B400": 400, "B500": 500}   # f_yk (MPa); NP EN 1992-1-1 / LNEC E 460
ACO_ESTRUTURAL = dict(profiles.GRADES)


def materiais(betao=None, aco=None, gamma_c=1.5, gamma_s=1.15, alpha_cc=1.0):
    out = {"fonte": "NP EN 1992-1-1 (f_cd = α_cc·f_ck/γ_c ; f_yd = f_yk/γ_s); coeficientes usuais do Anexo Nacional português — a verificar"}
    if betao:
        m = re.fullmatch(r"C?(\d{2})/(\d{2})", str(betao).upper().replace(" ", ""))
        if not m: raise ValueError("classe de betão inválida (ex.: C25/30)")
        fck = int(m.group(1)); out.update(betao="C%s/%s" % m.groups(), fck_MPa=fck, fcd_MPa=alpha_cc * fck / gamma_c,
                                          fctm_MPa=0.30 * fck ** (2 / 3) if fck <= 50 else None, gamma_c=gamma_c, alpha_cc=alpha_cc)
    if aco:
        k = re.sub(r"[^A-Z0-9]", "", str(aco).upper())[:4]
        if k in ACO_ESTRUTURAL:
            out.update(aco=k, fy_MPa=ACO_ESTRUTURAL[k], nota_aco="aço estrutural, t ≤ 40 mm (γ_M0 conforme NP EN 1993-1-1)")
        elif k in ACO_ARMADURAS:
            fyk = ACO_ARMADURAS[k]; out.update(aco=k, fyk_MPa=fyk, fyd_MPa=fyk / gamma_s, gamma_s=gamma_s)
        else: raise ValueError("classe de aço desconhecida: %s" % aco)
    return out


def ec2_seccao(m_ed_knm, b_m, d_m, betao, aco, h_m=None, v_ed_kn=0.0):   # sem classes por omissão (erro silencioso)
    mat = materiais(betao, aco)
    h = h_m if h_m else d_m + 0.05
    r = ec2.design_section(float(m_ed_knm), float(v_ed_kn or 0), b_m=float(b_m), h_m=float(h), d_m=float(d_m),
                           fck=mat["fck_MPa"], fyk=mat["fyk_MPa"])
    r["materiais"] = mat
    if not h_m: r["nota_h"] = "h não indicado: assumido h = d + 0,05 m (só afeta As,máx)"
    return r


def ec3_perfil_props(perfil, aco):
    name = re.sub(r"\s+", "", str(perfil).upper())
    p = profiles.PROFILE_DATA.get(name)
    if not p: raise ValueError("perfil desconhecido: %s" % perfil)
    return p, ACO_ESTRUTURAL[re.sub(r"[^A-Z0-9]", "", str(aco).upper())[:4]]


def ec3_perfil(perfil, aco, m_ed_knm=0.0, v_ed_kn=0.0, gamma_m0=1.0):
    name = re.sub(r"\s+", "", str(perfil).upper())
    p = profiles.PROFILE_DATA.get(name)
    if not p: raise ValueError("perfil desconhecido: %s" % perfil)
    fy = ACO_ESTRUTURAL[re.sub(r"[^A-Z0-9]", "", str(aco).upper())[:4]]
    cls = profiles.classify(name, fy)
    r = ec3.verify(float(m_ed_knm or 0), float(v_ed_kn or 0), wpl_y_cm3=p["Wpl"], wel_y_cm3=p["Wel"], av_cm2=p["Av"], fy_mpa=fy,
                   section_class=cls.get("class", 1) if isinstance(cls, dict) else 1, gamma_m0=float(gamma_m0), tw_mm=p["tw"], h_mm=p["h"], tf_mm=p["tf"])
    return {"perfil": name, "propriedades": {k: p[k] for k in ("A", "Iy", "Iz", "Wel", "Wpl", "Av", "h", "b", "tw", "tf")},
            "fy_MPa": fy, "classe": cls, "verificacao": r}


def tracao(area_cm2, aco, gamma_m0=1.0):
    fy = ACO_ESTRUTURAL[re.sub(r"[^A-Z0-9]", "", str(aco).upper())[:4]]
    return {"N_pl_Rd_kN": float(area_cm2) * 100 * fy / gamma_m0 / 1000, "fy_MPa": fy, "formula": "N_pl,Rd = A·f_y/γ_M0"}


from . import especialista as esp  # noqa: E402  (usa ec3_perfil_props definido acima)

ENGINES = {
    "puncoamento_ec2": (esp.puncoamento_ec2, "v_ed_kn, d_m, fck_mpa, rho_l (percent), pilar_a_m, pilar_b_m, beta, gamma_c"),
    "esbelteza_ec2": (esp.esbelteza_ec2, "l0_m, b_m, h_m, n_ed_kn, fck_mpa, A, B, C, gamma_c"),
    "encurvadura_lateral_ec3": (esp.encurvadura_lateral_ec3, "perfil, aco, vao_m, c1, curva, gamma_m1"),
    "capacidade_carga_ec7": (esp.capacidade_carga_ec7, "b_m, l_m, profundidade_m, phi_graus, gamma_kn_m3, c_kpa"),
    "forcas_laterais_ec8": (esp.forcas_laterais_ec8, "f_b_kn, cotas_m=[...], massas_t=[...], altura_total_m, ct"),
    "sabine": (esp.sabine, "comprimento_m, largura_m, altura_m, alpha_piso, alpha_teto, alpha_paredes"),
    "madeira_flexao_ec5": (esp.madeira_flexao_ec5, "b_m, h_m, k_mod, classe, gamma_m"),
    "perdas_termicas": (esp.perdas_termicas, "u_w_m2k, area_m2, delta_t_k, psi_w_mk, comprimento_ponte_m"),
    "perda_carga_darcy": (esp.perda_carga_darcy, "caudal_l_s, diametro_m, comprimento_m, f"),
    "categoria_risco_ut1": (esp.categoria_risco_ut1, "altura_m, pisos_abaixo"),
    "rampa_acessivel": (esp.rampa_acessivel, "desnivel_m"),
    "combinacoes_pais": (jurisdicao.combinacoes_pais, "g, q, pais (código: PT, UK, US, CA, SA, AE, EG, ZA, CO, EU), psi0"),
    "amarracao_ec2": (cp2.amarracao_ec2, "diametro_mm, betao_fck, aco_fyk, aderencia, as_req_cm2, as_prov_cm2, percentagem_emendada"),
    "laje_duas_direcoes": (cp2.laje_duas_direcoes, "lx, ly, espessura (m), g2_kn_m2 (revestimentos), q_kn_m2, apoios, betao_fck, aco_fyk, d_m"),
    "viga_continua": (cp2.viga_continua, "vaos [m], cargas_kn_m (por vão), cargas_pontuais"),
    "alvenaria": (cp2.alvenaria, "area_m2 ou comprimento_m+altura_m, vaos, material, perdas_pct, reboco, bloco_comprimento_cm, bloco_altura_cm"),
    "pintura": (cp2.pintura, "comprimento_m, largura_m, pe_direito_m, portas, janelas, demaos, incluir_teto, rendimento_m2_l"),
    "ladrilho": (cp2.ladrilho, "area_m2, comprimento_cm, largura_cm, junta_mm, assentamento, perdas_pct, pecas_por_caixa"),
    "betao_volume": (cp2.betao_volume, "comprimento_m, largura_m, espessura_cm"),
    "cobertura_inclinada": (cp2.cobertura_inclinada, "area_projetada_m2, inclinacao_pct, material, cumeeira_ml, rincoes_ml, lorocas_ml, beirados_ml, empenas_ml"),
    "impermeabilizacao_terraco": (cp2.impermeabilizacao_terraco, "area_m2, perimetro_m, altura_remate_m, sistema"),
    "canalizacao_dtu": (cp2.canalizacao_dtu, "aparelhos (lista), pente, agua"),
    "viga_calculo": (jurisdicao.viga_calculo, "vao, g, q, largura_influencia, pais, apoio, imperial"),
    "conversao_unidades": (jurisdicao.conversao_unidades, "valor, de (psf, psi, ksi, ft, in, kip, kip-ft, plf, klf, pcf, mph, °F...), para (kN/m2, MPa, m, mm, kN, kN.m, kN/m, m/s, °C...)"),
    "combinacoes_ec0": (esp.combinacoes_ec0, "g, q, categoria, gamma_g, gamma_q, psi0, psi1, psi2"),
    "esforco_transverso_ec2": (esp.esforco_transverso_ec2, "bw_m, d_m, fck_mpa, as_cm2, v_ed_kn, fyk_mpa, cot_theta"),
    "ligacao_aparafusada_ec3": (esp.ligacao_aparafusada_ec3, "diametro_mm, classe, n_parafusos, planos_corte, area_as_mm2, gamma_m2"),
    "pressao_vento": (esp.pressao_vento, "qp_kpa, cpe, cpi, vb_m_s, rho"),
    "lei_da_massa": (esp.lei_da_massa, "massa_kg_m2, frequencia_hz"),
    "escada": (esp.escada, "altura_piso_m, espelho_max_m, cobertor_min_m"),
    "laje_uma_direcao": (esp.laje_uma_direcao, "vao_m, p_ed_kn_m2, d_m, betao, aco, apoio"),
    "pilar_curto_ec2": (esp.pilar_curto_ec2, "b_m, h_m, betao, aco, as_cm2"),
    "impulso_rankine": (esp.impulso_rankine, "altura_m, gamma_kn_m3, phi_graus, sobrecarga_kpa"),
    "rgeu_area_bruta": (esp.rgeu_area_bruta, "tipologia"),
    "viga_simplesmente_apoiada": (beam.simply_supported, "span_m, udl_kn_m, point_loads=[[P_kN, a_m]], e_gpa, i_cm4"),
    "consola": (beam.cantilever, "length_m, udl_kn_m, tip_load_kn, e_gpa, i_cm4"),
    "materiais": (materiais, "betao (ex. C30/37), aco (ex. A500, S275), gamma_c, gamma_s, alpha_cc"),
    "armadura_flexao_ec2": (ec2_seccao, "m_ed_knm, b_m, d_m, h_m, betao, aco, v_ed_kn"),
    "perfil_aco_ec3": (ec3_perfil, "perfil (ex. IPE300), aco (S235/S275/S355), m_ed_knm, v_ed_kn"),
    "tracao_aco": (tracao, "area_cm2, aco, gamma_m0"),
    "paredes_compartimento": (medicoes.paredes_compartimento, "comprimento_m, largura_m, pe_direito_m, vaos=[[largura_m, altura_m, quantidade]], incluir_teto"),
    "peso_varoes": (medicoes.varoes, "quantidade, diametro_mm, comprimento_m, densidade_kg_m3"),
    "laje": (medicoes.laje, "comprimento_m, largura_m, espessura_m"),
    "escavacao": (medicoes.escavacao, "comprimento_m, largura_m, profundidade_m, empolamento_pct"),
}


ALIASES = {   # nomes que o modelo usa para o mesmo parâmetro (medição AC-EXP-02: 'rho_l' e 'vao_m' em falta)
    "rho_l": ("rho", "rho_l_percent", "rho_l_pct", "taxa_armadura", "rho_percent", "ratio"),
    "vao_m": ("l_m", "span_m", "comprimento_m", "vao", "length_m", "l", "span"),
    "pilar_a_m": ("a_m", "c_m", "pilar_m", "lado_pilar_m", "column_a_m", "pilar_lado_m"),
    "pilar_b_m": ("b_m", "column_b_m"),
    "v_ed_kn": ("ved_kn", "v_ed", "ved"),
    "fck_mpa": ("fck",),
    "phi_graus": ("phi", "phi_deg", "angulo_atrito"),
    "gamma_kn_m3": ("gamma", "peso_volumico"),
    "profundidade_m": ("d_m", "depth_m", "d"),
    "desnivel_m": ("h_m", "altura_m", "desnivel", "h"),
    "altura_piso_m": ("piso_a_piso_m", "altura_m", "h_m", "pe_direito_m"),
    "bw_m": ("b_m", "largura_m"),
    "fck_mpa": ("fck",),
    "massa_kg_m2": ("m_kg_m2", "massa", "m"),
    "frequencia_hz": ("f_hz", "frequencia", "f"),
    "p_ed_kn_m2": ("p_ed", "q_ed_kn_m2", "carga_kn_m2", "q_kn_m2"),
    "g": ("g_kn_m2", "permanente", "G", "D", "d", "dead", "dead_load", "D_kn_m2", "cm", "CM"),
    "q": ("q_kn_m2", "sobrecarga", "Q", "L", "l", "live", "live_load", "L_kn_m2", "cv", "CV"),
    "vao": ("vao_m", "span_m", "span", "span_ft", "l_m", "comprimento_m", "length_m", "l"),
    "largura_influencia": ("largura_influencia_m", "tributary_width", "tributary_width_ft", "largura_m", "b_inf", "largura"),
    "diametro_mm": ("phi", "phi_mm", "bar_mm", "diametro", "d_barra", "o_mm", "diameter_mm"),
    "betao_fck": ("fck", "fck_mpa"), "aco_fyk": ("fyk", "fyk_mpa"),
    "espessura": ("h", "h_m", "espessura_m", "thickness_m"),
    "g2_kn_m2": ("revestimentos", "revestimentos_kn_m2", "g2", "g_revest", "cargas_permanentes_adicionais"),
    "q_kn_m2": ("q", "sobrecarga", "sobrecarga_kn_m2"),
    "vaos": ("vaos_m", "spans", "spans_m", "comprimentos"),
    "cargas_kn_m": ("carga_kn_m", "q_kn_m", "udl", "udl_kn_m", "p_kn_m", "carga"),
    "area_m2": ("area", "superficie_m2", "superficie"),
    "pe_direito_m": ("altura_m", "pe_direito", "altura"),
    "area_projetada_m2": ("area_m2", "area_planta_m2", "superficie_projetada"),
    "inclinacao_pct": ("pendente_pct", "inclinacao", "pente_pct"),
    "perimetro_m": ("perimetro",),
    "valor": ("value", "v", "quantidade", "amount"),
    "de": ("from", "from_unit", "unidade_origem", "unit_from", "de_unidade"),
    "para": ("to", "to_unit", "unidade_destino", "unit_to", "para_unidade"),
    "diametro_mm": ("d_mm", "diametro", "m"),
}


def _resolve(engine, fn, params):
    """Junta sinónimos e nomes próximos aos parâmetros do motor; nunca inventa valores."""
    import difflib
    sig = inspect.signature(fn).parameters
    out = {k: v for k, v in params.items() if k in sig}
    for k in sig:
        if k in out: continue
        cands = [a for a in ALIASES.get(k, ()) if a in params and a not in sig]
        if not cands:
            cands = difflib.get_close_matches(k, [x for x in params if x not in sig], n=1, cutoff=0.75)
        if cands: out[k] = params[cands[0]]; out.setdefault("__consumidos__", set()).add(cands[0])
    return out


def run(engine, params):
    if engine not in ENGINES: raise ValueError("motor desconhecido: %s" % engine)
    fn = ENGINES[engine][0]
    resolved = _resolve(engine, fn, {k: v for k, v in (params or {}).items() if v is not None})
    used = resolved.pop("__consumidos__", set())   # sinónimos usados não são "ignorados"
    params = resolved | {k: v for k, v in (params or {}).items()
                         if v is not None and k not in inspect.signature(fn).parameters and k not in used}
    accepted = set(inspect.signature(fn).parameters)
    clean = {k: v for k, v in (params or {}).items() if v is not None and k in accepted}
    ignored = sorted(k for k, v in (params or {}).items() if v is not None and k not in accepted)
    out = _round(fn(**clean))
    if ignored: out["parametros_ignorados"] = ignored   # o motor não usa estes dados: dito explicitamente
    return out


def _round(x):
    if isinstance(x, float): return round(x, 6) if math.isfinite(x) else None
    if isinstance(x, dict): return {k: _round(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)): return [_round(v) for v in x]
    return x
