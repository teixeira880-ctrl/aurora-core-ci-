import re


def numeros(txt):
    out = []
    for m in re.findall(r"\d[\d .,]*\d|\d", txt or ""):
        s = m.strip().replace(" ", "")
        if "," in s:
            s = s.replace(".", "").replace(",", ".")
        elif s.count(".") > 1:
            s = s.replace(".", "")
        try:
            out.append(float(s))
        except ValueError:
            pass
    return out


def acertou(txt, valor, tol=0.005):
    return any(abs(n - valor) <= max(tol * abs(valor), 0.01) for n in numeros(txt))
