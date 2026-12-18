import re
VALIDAS = {1, 2, 5, 10, 20, 25, 50, 75, 100, 125, 150, 200, 250, 500, 1000, 2000, 2500, 5000, 10000, 20000, 25000}


def escala(texto):
    t = texto or ""
    for m in re.finditer(r"(?i)(escala|[ée]chelle|scale|esc\.)\s*:?\s*1\s*[:/]\s*(\d+)", t):
        if int(m.group(2)) in VALIDAS:
            return int(m.group(2))
    for m in re.finditer(r"1\s*[:/]\s*(\d+)", t):
        if int(m.group(1)) in VALIDAS:
            return int(m.group(1))
    return None
