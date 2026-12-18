from precos import preco_linha


def total(linhas, iva_pct=23):
    return round(sum(preco_linha(q, p, iva_pct) for q, p in linhas), 2)


def resumo(linhas, iva_pct=23):
    sem = total(linhas, 0)
    com = total(linhas, iva_pct)
    return {"sem_iva": sem, "iva": round(com - sem, 2), "com_iva": com}
