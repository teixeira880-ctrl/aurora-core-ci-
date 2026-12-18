"""Estática de vigas isostáticas — extraído sem alterações de ConstruPilot (teixeira880-ctrl/construpilot.pt,
backend/engines/structuro_calc.py @ e33554d, linhas 273-367: trap_moment, _trap_deflection, beam_response).
A consola (cantilever) e a função simply_supported são da Aurora. Unidades: m, kN, kN/m, kN·m, EI em kN·m².
"""
from __future__ import annotations

import math


def trap_moment(length: float, total: float, ramp: float, x: float) -> float:
    """Moment fléchissant exact d'un trapèze symétrique (charge totale `total`, rampes `ramp`)
    sur poutre isostatique. Triangle : ramp = L/2. Intensité de plateau p = W/(L−a)."""
    if total == 0:
        return 0.0
    a = ramp
    p = total / (length - a)
    xs = min(x, length - x)            # symétrie
    r = total / 2
    if xs <= a:
        loads = p / a * xs ** 3 / 6
    else:
        loads = p * (xs * a / 2 - a * a / 3) + p * (xs - a) ** 2 / 2
    return r * xs - loads


def _trap_deflection(length: float, traps: list[tuple[float, float]], ei: float, n: int = 2000) -> list[float]:
    """Flèche (m) des charges trapézoïdales par double intégration numérique de M/EI
    (n segments, conditions v(0)=v(L)=0). Superposée à la solution fermée udl/ponctuelles."""
    xs = [length * i / n for i in range(n + 1)]
    curv = [-sum(trap_moment(length, w, a, x) for w, a in traps) / ei for x in xs]
    h = length / n
    slope = [0.0]
    for i in range(n):
        slope.append(slope[-1] + (curv[i] + curv[i + 1]) * h / 2)
    disp = [0.0]
    for i in range(n):
        disp.append(disp[-1] + (slope[i] + slope[i + 1]) * h / 2)
    end = disp[-1]
    return [disp[i] - end * xs[i] / length for i in range(n + 1)]


def beam_response(length: float, udl: float, points: list[tuple[float, float]], ei: float | None = None,
                  traps: list[tuple[float, float]] | None = None) -> dict:
    """Exact statics; elastic deflection sampled at 401 stations, never a code check.

    `traps` : charges réparties triangulaires/trapézoïdales symétriques [(W total kN, rampe m)]
    transmises par une dalle portant dans deux sens. Sans `traps`, calcul historique inchangé.
    """
    traps = list(traps or [])
    if not math.isfinite(length) or length <= 0 or not math.isfinite(udl) or udl < 0:
        raise ValueError("Vão/carga inválidos")
    if ei is not None and (not math.isfinite(ei) or ei <= 0):
        raise ValueError("EI inválido")
    if any(not all(math.isfinite(v) for v in (p, x)) or p < 0 or x < 0 or x > length for p, x in points):
        raise ValueError("Carga pontual inválida")
    if any(not all(math.isfinite(v) for v in (w, a)) or w < 0 or a <= 0 or a > length / 2 + 1e-9
           for w, a in traps):
        raise ValueError("Carga trapezoidal inválida")
    traps = [(w, min(a, length / 2)) for w, a in traps]
    w_traps = sum(w for w, _ in traps)
    left = udl*length/2 + sum(p*(length-x)/length for p, x in points) + w_traps/2
    right = udl*length + sum(p for p, _ in points) + w_traps - left
    stations = sorted({0., length, *(x for _, x in points)})
    extrema = list(stations)
    for a, b in zip(stations, stations[1:]):
        if udl > 0:
            root = (left-w_traps/2-sum(p for p, x in points if x <= a))/udl
            if a < root < b:
                extrema.append(root)
    def moment(x):
        m = (left-w_traps/2)*x-udl*x*x/2-sum(p*max(0., x-a) for p, a in points)
        return m + sum(trap_moment(length, w, a, x) for w, a in traps)
    if traps:
        # Moment non quadratique : maximum recherché sur 2001 stations + stations singulières.
        extrema += [length * i / 2000 for i in range(2001)]
    xm = max(extrema, key=moment)
    formula = "RA=wL/2+ΣP(L-a)/L; RB=wL+ΣP-RA; M(x)=RA*x-w*x²/2-ΣP*max(x-a,0)"
    if traps:
        formula += ("; trapézio simétrico (W, rampa a) : p=W/(L−a), R=W/2, M(x≤a)=R·x−p·x³/(6a), M(a≤x≤L/2)=R·x−p(a·x/2−a²/3)−p(x−a)²/2")
    out = {"reaction_left_kn": left, "reaction_right_kn": right,
           "moment_max_knm": moment(xm), "moment_position_m": xm,
           "shear_max_kn": max(abs(left-sum(p for p,x in points if x==0)),
                               abs(right-sum(p for p,x in points if x==length))),
           "deflection_sampled_mm": None,
           "formula": formula}
    if ei is not None:
        def displacement(x):
            value = udl*x*(length**3-2*length*x*x+x**3)/(24*ei)
            for p, a in points:
                b = length-a
                if x <= a:
                    value += p*b*x*(length**2-b*b-x*x)/(6*length*ei)
                else:
                    z = length-x
                    value += p*a*z*(length**2-a*a-z*z)/(6*length*ei)
            return value
        if traps:
            extra = _trap_deflection(length, traps, ei)   # 2000 segments → stations i*5 = 401 points
            out["deflection_sampled_mm"] = max(displacement(length*i/400) + extra[i*5] for i in range(401))*1000
        else:
            out["deflection_sampled_mm"] = max(displacement(length*i/400) for i in range(401))*1000
        out["deflection_note"] = ("Máximo amostrado (401 pontos), EI fornecido, elástico NÃO fendilhado, sem fluência: utilizar a flecha fendilhada a longo prazo para a verificação.")
    return out



# ---------------------------------------------------------------- Aurora (sobre beam_response)
def simply_supported(span_m, udl_kn_m=0.0, point_loads=(), e_gpa=None, i_cm4=None):
    """Viga simplesmente apoiada. point_loads: [(P kN, a m a partir do apoio esquerdo)]."""
    ei = e_gpa * 1e6 * i_cm4 * 1e-8 if e_gpa and i_cm4 else None      # kN·m²
    r = beam_response(float(span_m), float(udl_kn_m), [(float(p), float(a)) for p, a in point_loads], ei)
    return {"tipo": "viga simplesmente apoiada", "R_A_kN": r["reaction_left_kn"], "R_B_kN": r["reaction_right_kn"],
            "M_max_kNm": r["moment_max_knm"], "x_M_max_m": r["moment_position_m"], "V_max_kN": r["shear_max_kn"],
            "flecha_max_mm": r["deflection_sampled_mm"], "formula": r["formula"],
            "fonte": "ConstruPilot structuro_calc.beam_response (estática exata; flecha elástica amostrada)"}


def cantilever(length_m, udl_kn_m=0.0, tip_load_kn=0.0, e_gpa=None, i_cm4=None):
    """Consola encastrada com carga uniforme e/ou carga na extremidade livre."""
    L, w, P = float(length_m), float(udl_kn_m), float(tip_load_kn)
    if not (math.isfinite(L) and L > 0 and w >= 0 and P >= 0): raise ValueError("Consola: valores inválidos")
    out = {"tipo": "consola", "V_encastramento_kN": w * L + P, "M_encastramento_kNm": w * L * L / 2 + P * L,
           "formula": "V=wL+P ; M=wL²/2+PL ; δ=wL⁴/(8EI)+PL³/(3EI)", "fonte": "Aurora (fórmulas fechadas)", "flecha_max_mm": None}
    if e_gpa and i_cm4:
        ei = e_gpa * 1e6 * i_cm4 * 1e-8
        out["flecha_max_mm"] = (w * L ** 4 / (8 * ei) + P * L ** 3 / (3 * ei)) * 1000
    return out
