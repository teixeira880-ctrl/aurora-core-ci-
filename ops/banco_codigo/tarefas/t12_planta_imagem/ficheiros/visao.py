def preparar_pdf(paginas):
    out = []
    for i, p in enumerate(paginas, 1):
        if len(p["texto"]) > 200:
            out.append({"pagina": i, "texto": p["texto"], "imagem": None})
        else:
            out.append({"pagina": i, "texto": None, "imagem": p["imagem"]})
    return out
