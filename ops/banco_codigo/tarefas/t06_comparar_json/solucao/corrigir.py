def _norm(v):
    if isinstance(v, (list, tuple)):
        return sorted(_norm(x) for x in v)
    s = " ".join(str(v).split()).lower()
    if "," in s:
        return sorted(p.strip() for p in s.split(",") if p.strip())
    return s


def campo_certo(esperado, obtido):
    if isinstance(esperado, bool) or isinstance(obtido, bool):
        return isinstance(obtido, bool) and isinstance(esperado, bool) and esperado == obtido
    if isinstance(esperado, (int, float)):
        try:
            return abs(float(obtido) - esperado) <= 0.005 * max(abs(esperado), 1e-9)
        except (TypeError, ValueError):
            return False
    a, b = _norm(esperado), _norm(obtido)
    if isinstance(a, list) or isinstance(b, list):
        a = a if isinstance(a, list) else [a]; b = b if isinstance(b, list) else [b]
    return a == b
