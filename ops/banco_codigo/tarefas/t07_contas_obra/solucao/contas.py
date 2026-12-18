import math


def degraus(altura_cm, espelho_max_cm):
    n = math.ceil(round(altura_cm / espelho_max_cm, 9))
    return n, round(altura_cm / n, 2)


def blocos_a_comprar(area_m2, blocos_por_m2, perdas_pct):
    return math.ceil(round(area_m2 * blocos_por_m2 * (1 + perdas_pct / 100), 6))
