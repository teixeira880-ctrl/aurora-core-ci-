LIMITE = 2500


def ler_tracos(pagina):
    """pagina: lista de traços (x1, y1, x2, y2). Devolve (tracos, cortado)."""
    tracos = []
    for t in pagina:
        if len(tracos) >= LIMITE:
            break
        tracos.append(t)
    return tracos, False


def area_retangulo(tracos):
    """Área do retângulo envolvente de todos os traços (m², coordenadas em metros)."""
    if not tracos:
        return 0.0
    xs = [v for t in tracos for v in (t[0], t[2])]
    ys = [v for t in tracos for v in (t[1], t[3])]
    return (max(xs) - min(xs)) * (max(ys) - min(ys))
