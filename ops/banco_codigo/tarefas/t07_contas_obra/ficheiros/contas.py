def degraus(altura_cm, espelho_max_cm):
    n = round(altura_cm / espelho_max_cm)
    return n, round(altura_cm / n, 2)


def blocos_a_comprar(area_m2, blocos_por_m2, perdas_pct):
    return int(area_m2 * blocos_por_m2 * (1 + perdas_pct / 100))
