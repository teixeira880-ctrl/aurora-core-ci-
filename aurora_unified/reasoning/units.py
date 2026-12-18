"""Closed unit table for dimensional analysis. Dimensions only (no scale): L length, M mass, T time, EUR money,
PCT percent marker (so `1 + taxa` with taxa in % is caught), ANG angle. Unknown unit -> None (the check reports it)."""
import re

_B = {  # base symbol -> dims
    "m": {"L": 1}, "km": {"L": 1}, "cm": {"L": 1}, "mm": {"L": 1}, "metro": {"L": 1}, "metros": {"L": 1},
    "ha": {"L": 2},
    "l": {"L": 3}, "litro": {"L": 3}, "litros": {"L": 3}, "ml": {"L": 3},
    "kg": {"M": 1}, "g": {"M": 1}, "t": {"M": 1}, "ton": {"M": 1}, "toneladas": {"M": 1}, "tonelada": {"M": 1},
    "s": {"T": 1}, "seg": {"T": 1}, "min": {"T": 1}, "h": {"T": 1}, "hora": {"T": 1}, "horas": {"T": 1},
    "dia": {"T": 1}, "dias": {"T": 1}, "mês": {"T": 1}, "mes": {"T": 1}, "meses": {"T": 1}, "ano": {"T": 1}, "anos": {"T": 1},
    "n": {"M": 1, "L": 1, "T": -2}, "kn": {"M": 1, "L": 1, "T": -2},
    "pa": {"M": 1, "L": -1, "T": -2}, "kpa": {"M": 1, "L": -1, "T": -2}, "mpa": {"M": 1, "L": -1, "T": -2},
    "j": {"M": 1, "L": 2, "T": -2}, "kj": {"M": 1, "L": 2, "T": -2}, "w": {"M": 1, "L": 2, "T": -3}, "kw": {"M": 1, "L": 2, "T": -3},
    "kwh": {"M": 1, "L": 2, "T": -2},
    "$": {"EUR": 1}, "dollar": {"EUR": 1}, "dollars": {"EUR": 1}, "dólar": {"EUR": 1}, "dólares": {"EUR": 1}, "cents": {"EUR": 1},
    "usd": {"EUR": 1}, "hour": {"T": 1}, "hours": {"T": 1}, "minute": {"T": 1}, "minutes": {"T": 1}, "day": {"T": 1}, "days": {"T": 1},
    "week": {"T": 1}, "weeks": {"T": 1}, "month": {"T": 1}, "months": {"T": 1}, "year": {"T": 1}, "years": {"T": 1}, "second": {"T": 1},
    "seconds": {"T": 1}, "mile": {"L": 1}, "miles": {"L": 1}, "feet": {"L": 1}, "foot": {"L": 1}, "ft": {"L": 1}, "inch": {"L": 1},
    "inches": {"L": 1}, "yard": {"L": 1}, "yards": {"L": 1}, "mph": {"L": 1, "T": -1}, "pounds": {"M": 1}, "pound": {"M": 1},
    "lb": {"M": 1}, "lbs": {"M": 1}, "ounces": {"M": 1}, "oz": {"M": 1}, "gallon": {"L": 3}, "gallons": {"L": 3}, "liters": {"L": 3},
    "liter": {"L": 3}, "items": {}, "people": {}, "units": {}, "count": {}, "eggs": {}, "times": {},
    "€": {"EUR": 1}, "eur": {"EUR": 1}, "euro": {"EUR": 1}, "euros": {"EUR": 1},
    "%": {"PCT": 1}, "°": {"ANG": 1}, "graus": {"ANG": 1}, "rad": {"ANG": 1},
    "minuto": {"T": 1}, "minutos": {"T": 1}, "segundo": {"T": 1}, "segundos": {"T": 1}, "semana": {"T": 1}, "semanas": {"T": 1},
    "quilómetros": {"L": 1}, "quilometros": {"L": 1}, "km2": {"L": 2}, "quilogramas": {"M": 1}, "quilograma": {"M": 1},
    "kgf": {"M": 1}, "1": {}, "-": {}, "adimensional": {}, "dimensionless": {}, "constante": {}, "escala": {}, "salas": {}, "sala": {},
    "tanque": {}, "tanques": {}, "artigos": {}, "artigo": {}, "percurso": {}, "un": {}, "unid": {}, "unidade": {}, "unidades": {}, "adim": {}, "fração": {}, "fracao": {},
    "blocos": {}, "bloco": {}, "sacos": {}, "saco": {}, "pessoas": {}, "itens": {}, "vezes": {}, "demãos": {}, "demaos": {},
    "prestações": {}, "prestacoes": {}, "nota": {}, "valores": {}, "pontos": {},
}
_SUP = str.maketrans("²³¹⁻⁰⁴", "231-04")
_TOK = re.compile(r"^([^\d\^\-]+|1|-)(?:\^?(-?\d+))?$")


def mul(a, b, k=1):
    out = dict(a)
    for d, e in b.items():
        out[d] = out.get(d, 0) + k * e
        if out[d] == 0: del out[d]
    return out


def power(a, n): return {d: e * n for d, e in a.items()} if n else {}


def _factor(tok):
    tok = tok.strip().translate(_SUP).lower()
    if not tok: return {}
    m = _TOK.match(tok)
    if not m: return None
    base, exp = m.group(1).strip(), int(m.group(2) or 1)
    if base not in _B: return None
    return power(_B[base], exp)


def parse(text):
    """'kN/m', 'kN·m', 'm²', 'm/s²', '€/mês', 'm3', '%'. Returns dims dict or None if any token is unknown."""
    t = (text or "").strip()
    t = re.sub(r"\(.*?\)|\[|\]", "", t).strip()
    if t in ("", "1", "-") or re.fullmatch(r"\d+\s*[-–a]\s*\d+", t): return {}      # "0-20": a grading scale
    t = re.sub(r"(?<=[a-zA-Z])(?=[23]$)|(?<=[a-zA-Z])(?=[23][/·*. ])", "^", t)   # m2 -> m^2
    parts = t.split("/")
    out = {}
    for i, part in enumerate(parts):
        for tok in re.split(r"[·*. ×]+", part):
            if not tok: continue
            f = _factor(tok)
            if f is None: return None
            out = mul(out, f, 1 if i == 0 else -1)
    return out


def show(d):
    if not d: return "adimensional"
    return "·".join("%s^%d" % (k, v) if v != 1 else k for k, v in sorted(d.items()))
