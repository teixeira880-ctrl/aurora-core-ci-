from precos import preco_linha


def total(linhas):
    return round(sum(preco_linha(q, p) for q, p in linhas), 2)
