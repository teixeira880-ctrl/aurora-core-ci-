import re


def escala(texto):
    m = re.search(r"1\s*[:/]\s*(\d+)", texto or "")
    return int(m.group(1)) if m else None
