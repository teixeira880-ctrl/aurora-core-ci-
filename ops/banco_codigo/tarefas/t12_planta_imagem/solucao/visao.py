import re


def _e_planta(p):
    t = p.get("texto") or ""
    return p.get("tracos", 0) >= 500 or (re.search(r"\b1\s*[:/]\s*\d+", t) is not None and re.search(r"\d\s*m(²|2)\b", t) is not None)


def preparar_pdf(paginas):
    out = []
    for i, p in enumerate(paginas, 1):
        if _e_planta(p):
            out.append({"pagina": i, "texto": (p["texto"] or "")[:8000], "imagem": p["imagem"], "planta": True})
        elif len(p["texto"]) > 200:
            out.append({"pagina": i, "texto": p["texto"], "imagem": None, "planta": False})
        else:
            out.append({"pagina": i, "texto": None, "imagem": p["imagem"], "planta": False})
    return out
