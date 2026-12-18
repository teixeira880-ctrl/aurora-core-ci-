"""Motores determinísticos de nível de projeto (Aurora, 2026-12-05). Metodologias públicas dos Eurocódigos e fórmulas
clássicas; coeficientes por omissão = valores recomendados (confirmar Anexo Nacional). Nenhum valida a segurança.
Unidades: m, kN, kN·m, MPa (N/mm²), kPa, graus."""
from __future__ import annotations

import math

from . import structuro_ec3 as ec3

FONTE_NA = "valores recomendados; confirmar no Anexo Nacional português"


def _pos(**kw):
    for k, v in kw.items():
        if not (isinstance(v, (int, float)) and math.isfinite(v) and v > 0): raise ValueError("%s inválido" % k)


def puncoamento_ec2(v_ed_kn, d_m, fck_mpa, rho_l, pilar_a_m, pilar_b_m=None, beta=1.0, gamma_c=1.5):
    """NP EN 1992-1-1 §6.4: pilar interior retangular, perímetro de controlo u1 a 2d (cantos arredondados)."""
    b = pilar_b_m or pilar_a_m
    _pos(v_ed_kn=v_ed_kn, d_m=d_m, fck_mpa=fck_mpa, rho_l=rho_l, pilar_a_m=pilar_a_m)
    rho = min(rho_l / 100 if rho_l > 0.1 else rho_l, 0.02)       # aceita 0,8 (%) ou 0,008
    dmm = d_m * 1000
    k = min(1 + math.sqrt(200 / dmm), 2.0)
    v_min = 0.035 * k ** 1.5 * math.sqrt(fck_mpa)
    v_rdc = max(0.18 / gamma_c * k * (100 * rho * fck_mpa) ** (1 / 3), v_min)
    u0 = 2 * (pilar_a_m + b) * 1000
    u1 = u0 + 2 * math.pi * 2 * dmm
    v_ed_u1 = beta * v_ed_kn * 1e3 / (u1 * dmm)
    v_ed_u0 = beta * v_ed_kn * 1e3 / (u0 * dmm)
    nu = 0.6 * (1 - fck_mpa / 250); fcd = fck_mpa / gamma_c
    v_rd_max = 0.4 * nu * fcd
    return {"k": k, "rho_l": rho, "v_Rd_c_MPa": v_rdc, "v_min_MPa": v_min, "u0_mm": u0, "u1_mm": u1,
            "v_Ed_u1_MPa": v_ed_u1, "v_Ed_u0_MPa": v_ed_u0, "v_Rd_max_MPa": v_rd_max,
            "armadura_de_puncoamento": "necessária" if v_ed_u1 > v_rdc else "não necessária",
            "face_do_pilar": "verifica" if v_ed_u0 <= v_rd_max else "NÃO verifica: aumentar secção/espessura",
            "formula": "k=1+√(200/d)≤2 ; v_Rd,c=0,18/γc·k·(100ρl·fck)^(1/3) ≥ 0,035k^1,5·fck^0,5 ; u1=2(a+b)+4πd ; "
                       "v_Ed=β·V_Ed/(u1·d) ; v_Rd,max=0,4·ν·fcd, ν=0,6(1−fck/250)",
            "fonte": "NP EN 1992-1-1 §6.4.3–6.4.5 (" + FONTE_NA + ")"}


def esbelteza_ec2(l0_m, b_m, h_m, n_ed_kn, fck_mpa, A=0.7, B=1.1, C=0.7, gamma_c=1.5):
    """NP EN 1992-1-1 §5.8.3.1 (secção retangular; eixo da menor inércia)."""
    _pos(l0_m=l0_m, b_m=b_m, h_m=h_m, n_ed_kn=n_ed_kn, fck_mpa=fck_mpa)
    i = min(b_m, h_m) / math.sqrt(12)
    lam = l0_m / i
    n = n_ed_kn * 1e3 / (b_m * h_m * 1e6 * fck_mpa / gamma_c)
    lam_lim = 20 * A * B * C / math.sqrt(n)
    return {"i_m": i, "lambda": lam, "n": n, "lambda_lim": lam_lim,
            "efeitos_2a_ordem": "a considerar (λ > λlim)" if lam > lam_lim else "podem ser ignorados (λ ≤ λlim)",
            "formula": "i=h/√12 ; λ=l0/i ; n=N_Ed/(Ac·fcd) ; λlim=20·A·B·C/√n", "fonte": "NP EN 1992-1-1 §5.8.3.1 (" + FONTE_NA + ")"}


def encurvadura_lateral_ec3(perfil, aco, vao_m, c1=1.0, curva=None, gamma_m1=1.0):
    """NP EN 1993-1-1 §6.3.2.2 (método geral), Mcr elástico com C1 (apoios em forquilha, carga no centro de corte)."""
    from . import ec3_perfil_props
    p, fy = ec3_perfil_props(perfil, aco)
    _pos(vao_m=vao_m)
    mcr = ec3.mcr_elastic(p["Iz"], p["It"], p["Iw"], vao_m, c1)
    w = p["Wpl"]
    lam = math.sqrt(w * 1e3 * fy / (mcr * 1e6))
    curva = curva or ("a" if p["h"] / p["b"] <= 2 else "b")
    alpha = {"a": 0.21, "b": 0.34, "c": 0.49, "d": 0.76}[curva]
    phi = 0.5 * (1 + alpha * (lam - 0.2) + lam ** 2)
    chi = min(1.0, 1 / (phi + math.sqrt(phi ** 2 - lam ** 2)))
    return {"perfil": perfil, "fy_MPa": fy, "Mcr_kNm": mcr, "lambda_LT": lam, "curva": curva, "alpha_LT": alpha,
            "chi_LT": chi, "M_b_Rd_kNm": chi * w * fy / 1000 / gamma_m1, "M_pl_Rd_kNm": w * fy / 1000,
            "formula": "Mcr=C1·π²EIz/L²·√(Iw/Iz+L²GIt/(π²EIz)) ; λLT=√(Wpl·fy/Mcr) ; Φ=0,5[1+α(λ−0,2)+λ²] ; "
                       "χ=1/(Φ+√(Φ²−λ²)) ; Mb,Rd=χ·Wpl·fy/γM1",
            "fonte": "NP EN 1993-1-1 §6.3.2.2, Quadros 6.3/6.4 (" + FONTE_NA + "); propriedades EN 10365"}


def capacidade_carga_ec7(b_m, l_m, profundidade_m, phi_graus, gamma_kn_m3, c_kpa=0.0):
    """NP EN 1997-1 Anexo D (condições drenadas), carga vertical centrada, sem fatores de profundidade/inclinação."""
    _pos(b_m=b_m, l_m=l_m, profundidade_m=profundidade_m, phi_graus=phi_graus, gamma_kn_m3=gamma_kn_m3)
    t = math.radians(phi_graus)
    nq = math.exp(math.pi * math.tan(t)) * math.tan(math.radians(45 + phi_graus / 2)) ** 2
    nc = (nq - 1) / math.tan(t); ng = 2 * (nq - 1) * math.tan(t)
    bl = min(b_m, l_m) / max(b_m, l_m)
    sq = 1 + bl * math.sin(t); sg = 1 - 0.3 * bl; sc = (sq * nq - 1) / (nq - 1)
    q = gamma_kn_m3 * profundidade_m
    qult = c_kpa * nc * sc + q * nq * sq + 0.5 * gamma_kn_m3 * min(b_m, l_m) * ng * sg
    return {"Nq": nq, "Nc": nc, "N_gamma": ng, "sq": sq, "s_gamma": sg, "sc": sc, "q_sobrecarga_kPa": q,
            "q_ult_kPa": qult, "R_kN": qult * b_m * l_m,
            "formula": "Nq=e^(π·tanφ)·tan²(45+φ/2) ; Nγ=2(Nq−1)tanφ ; sq=1+(B/L)sinφ ; sγ=1−0,3(B/L) ; "
                       "q_ult=c·Nc·sc+q·Nq·sq+0,5·γ·B·Nγ·sγ",
            "fonte": "NP EN 1997-1 Anexo D (informativo; valores característicos — aplicar coeficientes parciais)"}


def forcas_laterais_ec8(f_b_kn, cotas_m, massas_t, altura_total_m=None, ct=None):
    """NP EN 1998-1 §4.3.3.2.3 (deslocamentos proporcionais à altura) e T1=Ct·H^(3/4) (§4.3.3.2.2)."""
    _pos(f_b_kn=f_b_kn)
    z, m = [float(x) for x in cotas_m], [float(x) for x in massas_t]
    if len(z) != len(m) or not z: raise ValueError("cotas e massas com tamanhos diferentes")
    s = sum(a * b for a, b in zip(z, m))
    out = {"forcas_kN": [f_b_kn * a * b / s for a, b in zip(z, m)], "cotas_m": z,
           "formula": "Fi = Fb·zi·mi / Σ zj·mj", "fonte": "NP EN 1998-1 §4.3.3.2.3"}
    if altura_total_m and ct:
        out["T1_s"] = ct * altura_total_m ** 0.75
        out["formula_T1"] = "T1 = Ct·H^(3/4) (Ct: 0,085 pórtico metálico; 0,075 pórtico de betão; 0,050 outras), H ≤ 40 m"
    return out


def sabine(comprimento_m, largura_m, altura_m, alpha_piso, alpha_teto, alpha_paredes):
    _pos(comprimento_m=comprimento_m, largura_m=largura_m, altura_m=altura_m)
    v = comprimento_m * largura_m * altura_m; s_pl = comprimento_m * largura_m
    s_par = 2 * (comprimento_m + largura_m) * altura_m
    a = s_pl * alpha_piso + s_pl * alpha_teto + s_par * alpha_paredes
    return {"volume_m3": v, "area_absorcao_m2": a, "T_s": 0.161 * v / a, "formula": "A=ΣSi·αi ; T=0,161·V/A (Sabine)"}


def madeira_flexao_ec5(b_m, h_m, k_mod, classe="C24", gamma_m=1.3):
    """NP EN 1995-1-1 §2.4.1, §3.2 (madeira maciça): kh=min((150/h)^0,2;1,3) se h<150 mm."""
    fmk = {"C14": 14, "C16": 16, "C18": 18, "C20": 20, "C22": 22, "C24": 24, "C27": 27, "C30": 30, "C35": 35, "C40": 40}[str(classe).upper()]
    _pos(b_m=b_m, h_m=h_m, k_mod=k_mod)
    hmm = h_m * 1000
    kh = min((150 / hmm) ** 0.2, 1.3) if hmm < 150 else 1.0
    fmd = kh * k_mod * fmk / gamma_m
    w = b_m * h_m ** 2 / 6
    return {"f_m_k_MPa": fmk, "k_h": kh, "f_m_d_MPa": fmd, "W_m3": w, "M_Rd_kNm": fmd * 1e3 * w,
            "formula": "fm,d=kh·kmod·fm,k/γM ; W=b·h²/6 ; M_Rd=fm,d·W", "fonte": "NP EN 1995-1-1 §2.4.1, §3.2; EN 338"}


def perdas_termicas(u_w_m2k, area_m2, delta_t_k, psi_w_mk=0.0, comprimento_ponte_m=0.0):
    _pos(u_w_m2k=u_w_m2k, area_m2=area_m2, delta_t_k=delta_t_k)
    qc = u_w_m2k * area_m2 * delta_t_k; qp = psi_w_mk * comprimento_ponte_m * delta_t_k
    return {"Q_zona_corrente_W": qc, "Q_pontes_termicas_W": qp, "Q_total_W": qc + qp,
            "percentagem_pontes_termicas": 100 * qp / (qc + qp), "formula": "Q = U·A·ΔT + Σψ·L·ΔT"}


def perda_carga_darcy(caudal_l_s, diametro_m, comprimento_m, f):
    _pos(caudal_l_s=caudal_l_s, diametro_m=diametro_m, comprimento_m=comprimento_m, f=f)
    q = caudal_l_s / 1000; v = q / (math.pi * diametro_m ** 2 / 4)
    hf = f * comprimento_m / diametro_m * v * v / (2 * 9.81)
    return {"velocidade_m_s": v, "perda_carga_m": hf, "queda_pressao_kPa": hf * 9.81,
            "formula": "v=Q/(πD²/4) ; hf=f·(L/D)·v²/(2g) ; Δp=ρ·g·hf"}


def categoria_risco_ut1(altura_m, pisos_abaixo):
    """RJ-SCIE (DL 220/2008, Anexo III, Quadro I) — UT I habitacional: a categoria é a mais baixa que satisfaz TODOS os critérios."""
    lim = [(1, 9, 1), (2, 28, 3), (3, 50, 5)]
    cat_h = next((c for c, h, _ in lim if altura_m <= h), 4)
    cat_p = next((c for c, _, p in lim if pisos_abaixo <= p), 4)
    cat = max(cat_h, cat_p)
    return {"categoria": "%d.ª" % cat, "categoria_pela_altura": "%d.ª" % cat_h, "categoria_pelos_pisos_abaixo": "%d.ª" % cat_p,
            "fator_determinante": "altura" if cat_h > cat_p else ("pisos abaixo do plano de referência" if cat_p > cat_h else "ambos"),
            "fonte": "DL 220/2008, Anexo III, Quadro I (UT I: 1.ª ≤9 m e ≤1 piso; 2.ª ≤28 m e ≤3; 3.ª ≤50 m e ≤5; 4.ª acima)"}


def rampa_acessivel(desnivel_m):
    """DL 163/2006, Anexo, 2.5.1: ≤6 % até 0,6 m (projeção ≤10 m); ≤8 % até 0,4 m (projeção ≤5 m); interpolação admitida.
    Para desníveis entre 0,4 e 0,6 m interpola-se linearmente a inclinação máxima entre 8 % e 6 %."""
    _pos(desnivel_m=desnivel_m)
    h = desnivel_m
    if h <= 0.4: i = 8.0
    elif h <= 0.6: i = 8.0 - (h - 0.4) / 0.2 * 2.0
    else:
        return {"inclinacao_max_pct": None, "nota": "desnível > 0,6 m: dividir em lanços (cada um ≤ 0,6 m a ≤ 6 %) com patamares intermédios",
                "patamar_comprimento_min_m": 1.5, "fonte": "DL 163/2006, Anexo, 2.5.1, 2.5.5–2.5.6"}
    return {"inclinacao_max_pct": i, "projecao_horizontal_min_m": h / (i / 100), "inclinacao_6pct_projecao_m": h / 0.06,
            "patamar_comprimento_min_m": 1.5, "patamar_largura": "≥ largura da rampa",
            "nota": "entre 0,4 e 0,6 m a inclinação máxima é interpolada entre 8 % e 6 % (a 6 % cumpre sempre)",
            "fonte": "DL 163/2006, Anexo, 2.5.1 (interpolação admitida), 2.5.5–2.5.6 (patamares)"}


# ---------------------------------------------------------------- ciclo 2 (2026-12-05)
PSI_CAT = {"A": (0.7, 0.5, 0.3), "B": (0.7, 0.5, 0.3), "C": (0.7, 0.7, 0.6), "D": (0.7, 0.7, 0.6),
           "E": (1.0, 0.9, 0.8), "F": (0.7, 0.7, 0.6), "G": (0.7, 0.5, 0.3), "H": (0.0, 0.0, 0.0)}


def combinacoes_ec0(g, q, categoria="A", gamma_g=1.35, gamma_q=1.5, psi0=None, psi1=None, psi2=None):
    """NP EN 1990 §6.4.3.2 (6.10) e §6.5.3 — uma ação variável. ψ do Quadro A1.1 pela categoria (EN 1991-1-1)."""
    p0, p1, p2 = PSI_CAT[str(categoria).upper()[:1]]
    p0, p1, p2 = psi0 if psi0 is not None else p0, psi1 if psi1 is not None else p1, psi2 if psi2 is not None else p2
    return {"ELU_fundamental": gamma_g * g + gamma_q * q, "ELS_caracteristica": g + q, "ELS_frequente": g + p1 * q,
            "ELS_quase_permanente": g + p2 * q, "psi0": p0, "psi1": p1, "psi2": p2,
            "formula": "ELU: γG·G+γQ·Q ; car.: G+Q ; freq.: G+ψ1·Q ; q.perm.: G+ψ2·Q", "fonte": "NP EN 1990 §6.4.3.2, §6.5.3, Quadro A1.1"}


def esforco_transverso_ec2(bw_m, d_m, fck_mpa, as_cm2=None, v_ed_kn=None, fyk_mpa=500, cot_theta=2.5, gamma_c=1.5, gamma_s=1.15):
    """NP EN 1992-1-1 §6.2.2 (V_Rd,c) e §6.2.3 (estribos verticais, z=0,9d, V_Rd,max)."""
    _pos(bw_m=bw_m, d_m=d_m, fck_mpa=fck_mpa)
    dmm = d_m * 1000; k = min(1 + math.sqrt(200 / dmm), 2.0)
    out = {"k": k, "v_min_MPa": 0.035 * k ** 1.5 * math.sqrt(fck_mpa)}
    out["V_Rd_c_min_kN"] = out["v_min_MPa"] * bw_m * d_m * 1e3
    if as_cm2:
        rho = min(as_cm2 * 1e-4 / (bw_m * d_m), 0.02)
        v = 0.18 / gamma_c * k * (100 * rho * fck_mpa) ** (1 / 3) * bw_m * d_m * 1e3
        out.update(rho_l=rho, V_Rd_c_kN=max(v, out["V_Rd_c_min_kN"]))
    z = 0.9 * d_m; nu1 = 0.6 * (1 - fck_mpa / 250); fcd = fck_mpa / gamma_c; fywd = fyk_mpa / gamma_s
    out["z_m"] = z
    out["V_Rd_max_kN"] = bw_m * z * nu1 * fcd * 1e3 / (cot_theta + 1 / cot_theta)
    if v_ed_kn:
        out["Asw_s_cm2_m"] = v_ed_kn * 1e3 / (z * 1000 * fywd * cot_theta) * 10   # mm²/mm → cm²/m
        out["V_Ed_kN"] = v_ed_kn
        out["biela"] = "verifica" if v_ed_kn <= out["V_Rd_max_kN"] else "NÃO verifica (aumentar secção ou reduzir cot θ)"
        if "V_Rd_c_kN" in out: out["estribos"] = "necessários (cálculo)" if v_ed_kn > out["V_Rd_c_kN"] else "só armadura mínima"
    out["formula"] = ("k=1+√(200/d)≤2 ; V_Rd,c=0,18/γc·k·(100ρl·fck)^(1/3)·bw·d ≥ 0,035k^1,5·√fck·bw·d ; "
                      "Asw/s=V_Ed/(z·fywd·cotθ) ; V_Rd,max=bw·z·ν1·fcd/(cotθ+tanθ)")
    out["fonte"] = "NP EN 1992-1-1 §6.2.2, §6.2.3 (" + FONTE_NA + ")"
    return out


BOLT_AS = {12: 84.3, 16: 157, 20: 245, 22: 303, 24: 353, 27: 459, 30: 561}
BOLT_FUB = {"4.6": (400, 0.6), "4.8": (400, 0.5), "5.6": (500, 0.6), "5.8": (500, 0.5), "6.8": (600, 0.5), "8.8": (800, 0.6), "10.9": (1000, 0.5)}


def ligacao_aparafusada_ec3(diametro_mm, classe, n_parafusos=1, planos_corte=1, area_as_mm2=None, gamma_m2=1.25):
    """NP EN 1993-1-8 Quadro 3.4: F_v,Rd = αv·fub·As/γM2 (plano de corte pela rosca). αv=0,6 (4.6, 5.6, 8.8); 0,5 (4.8, 5.8, 6.8, 10.9)."""
    fub, av = BOLT_FUB[str(classe).replace(",", ".")]
    a = area_as_mm2 or BOLT_AS[int(diametro_mm)]
    f = av * fub * a / gamma_m2 / 1000
    return {"fub_MPa": fub, "alpha_v": av, "As_mm2": a, "Fv_Rd_por_plano_kN": f, "Fv_Rd_por_parafuso_kN": f * planos_corte,
            "Fv_Rd_ligacao_kN": f * planos_corte * n_parafusos,
            "formula": "Fv,Rd = αv·fub·As/γM2 (por plano) × planos × parafusos", "fonte": "NP EN 1993-1-8 §3.6.1, Quadro 3.4",
            "nota": "verificar também esmagamento (Fb,Rd) e distâncias aos bordos"}


def pressao_vento(qp_kpa=None, cpe=None, cpi=None, vb_m_s=None, rho=1.25):
    out = {}
    if vb_m_s: out["qb_Pa"] = 0.5 * rho * vb_m_s ** 2
    if qp_kpa is not None and cpe is not None:
        out["we_kPa"] = qp_kpa * cpe
        if cpi is not None:
            out["wi_kPa"] = qp_kpa * cpi; out["w_resultante_kPa"] = out["we_kPa"] - out["wi_kPa"]
    out["formula"] = "qb=½ρ·vb² ; we=qp(ze)·cpe ; wi=qp(zi)·cpi ; w=we−wi (positivo = pressão sobre a face exterior)"
    out["fonte"] = "NP EN 1991-1-4 §4.5, §5.2"
    return out


def lei_da_massa(massa_kg_m2, frequencia_hz):
    _pos(massa_kg_m2=massa_kg_m2, frequencia_hz=frequencia_hz)
    r = 20 * math.log10(massa_kg_m2 * frequencia_hz) - 47
    return {"R_dB": r, "ganho_duplicar_massa_dB": 20 * math.log10(2), "ganho_duplicar_frequencia_dB": 20 * math.log10(2),
            "formula": "R = 20·log10(m·f) − 47 (lei da massa, incidência de campo)", "fonte": "Acústica de edifícios (lei da massa)"}


def escada(altura_piso_m, espelho_max_m=0.18, cobertor_min_m=0.28, blondel_min=0.62, blondel_max=0.64):
    _pos(altura_piso_m=altura_piso_m)
    n = math.ceil(round(altura_piso_m / espelho_max_m, 6)); e = altura_piso_m / n
    c = max(cobertor_min_m, round(blondel_min - 2 * e, 3))
    if 2 * e + c > blondel_max: c = max(cobertor_min_m, round(blondel_max - 2 * e, 3))
    return {"n_espelhos": n, "espelho_m": e, "n_cobertores_lanco_unico": n - 1, "cobertor_m": c, "blondel_2e_mais_c_m": 2 * e + c,
            "blondel_ok": blondel_min - 1e-9 <= 2 * e + c <= blondel_max + 1e-9, "projecao_horizontal_m": (n - 1) * c,
            "formula": "n = ⌈H/e_max⌉ ; e = H/n ; 0,62 ≤ 2e + c ≤ 0,64 ; c ≥ c_min ; projeção = (n−1)·c",
            "fonte": "Regra de Blondel; DL 163/2006, Anexo, 2.4 (espelho ≤ 0,18 m; cobertor ≥ 0,28 m)"}


def laje_uma_direcao(vao_m, p_ed_kn_m2, d_m, betao, aco, apoio="simplesmente apoiada"):
    from . import ec2_seccao
    coef = {"simplesmente apoiada": 8, "consola": 2, "encastrada-apoiada": 8}[apoio]
    m = p_ed_kn_m2 * vao_m ** 2 / coef
    r = ec2_seccao(m, 1.0, d_m, betao, aco)
    return {"M_Ed_kNm_m": m, "As_cm2_m": r["flexure"]["as_cm2"], "mu": r["flexure"]["mu"], "z_m": r["flexure"]["z_m"],
            "As_min_cm2_m": r["flexure"]["as_min_cm2"], "formula": "M = p·L²/%d (por metro) ; As pela secção retangular b = 1 m" % coef,
            "fonte": "NP EN 1992-1-1 §6.1 (motor ConstruPilot structuro_ec2)"}


def pilar_curto_ec2(b_m, h_m, betao, aco, as_cm2):
    from . import materiais
    mat = materiais(betao, aco)
    nrd = b_m * h_m * mat["fcd_MPa"] * 1e3 + as_cm2 * 1e-4 * mat["fyd_MPa"] * 1e3
    return {"Ac_m2": b_m * h_m, "fcd_MPa": mat["fcd_MPa"], "fyd_MPa": mat["fyd_MPa"], "N_Rd_kN": nrd,
            "formula": "N_Rd = Ac·fcd + As·fyd (compressão centrada, secção bruta)", "fonte": "NP EN 1992-1-1 §6.1 (" + FONTE_NA + ")",
            "nota": "não inclui excentricidade mínima (e0 = max(h/30; 20 mm)) nem efeitos de 2.ª ordem"}


def impulso_rankine(altura_m, gamma_kn_m3, phi_graus, sobrecarga_kpa=0.0):
    _pos(altura_m=altura_m, gamma_kn_m3=gamma_kn_m3, phi_graus=phi_graus)
    s = math.sin(math.radians(phi_graus)); ka = (1 - s) / (1 + s)
    pq = ka * sobrecarga_kpa * altura_m; pg = 0.5 * ka * gamma_kn_m3 * altura_m ** 2
    return {"Ka": ka, "P_sobrecarga_kN_m": pq, "P_solo_kN_m": pg, "P_total_kN_m": pq + pg,
            "M_derrubador_base_kNm_m": pq * altura_m / 2 + pg * altura_m / 3,
            "formula": "Ka=(1−sinφ)/(1+sinφ) ; Pq=Ka·q·H (a H/2) ; Pγ=½·Ka·γ·H² (a H/3)", "fonte": "Teoria de Rankine (tardoz vertical liso, terrapleno horizontal)"}


RGEU_AREAS = {0: 35, 1: 52, 2: 72, 3: 91, 4: 105, 5: 122, 6: 134}


def rgeu_area_bruta(tipologia):
    t = int(str(tipologia).upper().replace("T", ""))
    if t not in RGEU_AREAS: raise ValueError("tipologia fora do quadro (T0–T6)")
    return {"tipologia": "T%d" % t, "area_bruta_min_m2": RGEU_AREAS[t],
            "fonte": "RGEU art. 67.º (redação do DL 650/75) — valores de fonte secundária; confirmar no Diário da República"}
