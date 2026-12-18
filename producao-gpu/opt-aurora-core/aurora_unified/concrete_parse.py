"""Deterministic parser for concrete-volume requests written as dimensions (C x L x A).

Only values written by the user are used. Derived values (area, unit conversions) are
computed here with Decimal, never by a language model. Returns None when the text is
not unambiguous, so the caller can fall back or abstain.
"""
import re
import unicodedata
from decimal import Decimal, InvalidOperation

UNIT = {"mm": Decimal("0.001"), "cm": Decimal("0.01"), "m": Decimal("1")}
N = r"(\d+(?:[.,]\d+)?)"
U = r"\s*(mm|cm|m)?(?![a-z0-9²³])"
X = r"\s*[x×*]\s*"
TRIPLE = re.compile(N + U + X + N + U + X + N + U)
PAIR = re.compile(N + U + X + N + U)
LONE = re.compile(r"(?<![\d.,x×*])\s*" + N + r"\s*(mm|cm|m)(?![a-z0-9²³])")
COUNT = re.compile(r"\b(\d+)\s+(sapatas|pilares|vigas|lajes|elementos|blocos|macicos|lintéis|linteis|muros|pecas)\b")
EXTRA = re.compile(N + r"\s*%")
WORDS_ONE = re.compile(r"\b(uma|um)\s+(sapata|pilar|viga|laje|elemento|bloco|macico|muro)\b")


def _fold(text):
    t = unicodedata.normalize("NFKD", (text or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c)).replace("×", "x")


def _dec(s):
    try:
        return Decimal(s.replace(",", "."))
    except InvalidOperation:
        return None


def _units(raw):
    """Propagate a unit leftwards inside one 'a x b x c unit' group. Missing final unit -> None."""
    vals = [raw[i] for i in range(0, len(raw), 2)]
    units = [raw[i] or None for i in range(1, len(raw), 2)]
    if units[-1] is None:
        return None
    for i in range(len(units) - 2, -1, -1):
        if units[i] is None:
            units[i] = units[i + 1]
    out = []
    for v, u in zip(vals, units):
        d = _dec(v)
        if d is None or d <= 0:
            return None
        out.append((v, u, d * UNIT[u]))
    return out


def missing_dimension(text):
    """True when the text gives exactly two dimensions (a x b) and no third length."""
    t = _fold(text)
    if TRIPLE.search(t) or len(PAIR.findall(t)) != 1:
        return False
    rest = EXTRA.sub(" ", PAIR.sub(" ", t))
    return not LONE.findall(rest) and not re.search(r"\d\s*m2|\d\s*m²", t)


def fmt(d):
    """Decimal -> plain string without exponent or trailing zeros."""
    s = format(d.normalize(), "f")
    return s


def parse(text):
    t = _fold(text)
    extras = EXTRA.findall(t)
    if len(extras) > 1:
        return None
    extra = _dec(extras[0]) if extras else Decimal(0)
    counts = COUNT.findall(t)
    if len(counts) > 1:
        return None
    count = int(counts[0][0]) if counts else 1
    if count < 1:
        return None

    triples = TRIPLE.findall(t)
    dims = None
    if len(triples) == 1:
        dims = _units(list(triples[0]))
    elif not triples:
        pairs = PAIR.findall(t)
        if len(pairs) == 1:
            pair = _units(list(pairs[0]))
            if pair is None:
                return None
            rest = PAIR.sub(" ", t)
            rest = EXTRA.sub(" ", rest)
            lone = LONE.findall(rest)
            if len(lone) != 1:
                return None
            third = _units(list(lone[0]))
            if third is None:
                return None
            dims = pair + third
    else:
        return None
    if not dims:
        return None

    length, width, height = (d[2] for d in dims)
    area = length * width * count
    thickness_cm = height * 100
    return {
        "dimensions": [{"written": v, "unit": u, "metres": fmt(m)} for v, u, m in dims],
        "count": count,
        "area_m2": fmt(area),
        "thickness_cm": fmt(thickness_cm),
        "extra_percent": fmt(extra),
        "method": "deterministic_dimensions",
    }
