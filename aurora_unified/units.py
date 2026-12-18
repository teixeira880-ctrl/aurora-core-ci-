"""Deterministic reading of quantities written in Portuguese or international notation (stdlib only, no I/O).

Used to validate the inputs of deterministic calculations (finding F02). Principles:
- numbers are parsed with Decimal, never float; "1.240" / "1,240" (one separator followed by exactly three digits,
  non-zero integer part) is AMBIGUOUS and is never guessed;
- a unit is never invented: a number without a unit stays unit-less and cannot feed a calculation;
- every quantity keeps its origin (character span and exact text), its unit, its physical dimension and, when a keyword
  binds it, its semantic role (area, thickness, length, width, height, volume, waste);
- conversions to SI are exact Decimal multiplications by powers of ten.
"""
import re, unicodedata
from decimal import Decimal, InvalidOperation


def fold(text):
    """Lower-case, accents removed, superscripts folded (m² -> m2). Same length as the input, so spans stay valid."""
    out = []
    for ch in text or "":
        n = "".join(c for c in unicodedata.normalize("NFKD", ch) if not unicodedata.combining(c)).lower()
        out.append(n if len(n) == 1 else (ch.lower() if len(ch.lower()) == 1 else " "))
    return "".join(out)


# ---------------------------------------------------------------- numbers
_SP = "[   ]"
NUMBER = re.compile(r"(?<![\w.,])([-−]?)(\d{1,3}(?:" + _SP + r"\d{3}(?!\d))+(?:[.,]\d+)?|\d+(?:[.,]\d+)*)")
_GROUPED = re.compile(r"\d{1,3}(?:\.\d{3})+|\d{1,3}(?:,\d{3})+")


def parse_number(token):
    """-> (Decimal | None, status) with status ok | ambiguous | invalid. A leading '-' / '−' is part of the token."""
    t = (token or "").strip().replace("−", "-")
    neg = t.startswith("-")
    t = t[1:] if neg else t
    m = re.fullmatch(r"(\d{1,3}(?:" + _SP + r"\d{3})+)(?:[.,](\d+))?", t)
    if m:                                                   # "1 240,5": spaces (incl. NBSP) group thousands
        t = re.sub(_SP, "", m.group(1)) + ("." + m.group(2) if m.group(2) else "")
    elif "." in t and "," in t:                             # both separators: the last one is the decimal mark
        dec = "." if t.rfind(".") > t.rfind(",") else ","
        intpart, _, frac = t.rpartition(dec)
        if not frac.isdigit() or not re.fullmatch(_GROUPED, intpart): return None, "invalid"
        t = re.sub(r"[.,]", "", intpart) + "." + frac
    elif t.count(".") + t.count(",") > 1:                   # one separator repeated: thousands only
        if not re.fullmatch(_GROUPED, t): return None, "invalid"
        t = re.sub(r"[.,]", "", t)
    elif t.count(".") + t.count(",") == 1:
        intpart, frac = re.split(r"[.,]", t)
        if len(frac) == 3 and intpart and intpart[0] != "0": return None, "ambiguous"   # 1.240 = 1240 (PT) or 1.24 (EN)?
        t = intpart + "." + frac
    if not re.fullmatch(r"\d+(?:\.\d+)?", t): return None, "invalid"
    try: v = Decimal(t)
    except InvalidOperation: return None, "invalid"
    return (-v if neg else v), "ok"


# ---------------------------------------------------------------- units
# canonical unit -> (dimension, exact factor to SI). Dimensions: L (m), L2 (m2), L3 (m3), PCT (%).
UNITS = {
    "mm": ("L", Decimal("0.001")), "cm": ("L", Decimal("0.01")), "dm": ("L", Decimal("0.1")), "m": ("L", Decimal(1)), "km": ("L", Decimal(1000)),
    "mm2": ("L2", Decimal("0.000001")), "cm2": ("L2", Decimal("0.0001")), "m2": ("L2", Decimal(1)), "km2": ("L2", Decimal(1000000)),
    "mm3": ("L3", Decimal("1E-9")), "cm3": ("L3", Decimal("0.000001")), "m3": ("L3", Decimal(1)),
    "%": ("PCT", Decimal(1)),
}
SI = {"L": "m", "L2": "m2", "L3": "m3", "PCT": "%"}
_SPELLED = [  # (regex on folded text, canonical unit); order matters: longest/most specific first
    (r"metros? quadrados?|square met(?:er|re)s?", "m2"), (r"metros? cubicos?|cubic met(?:er|re)s?", "m3"),
    (r"centimetros? quadrados?", "cm2"), (r"centimetros? cubicos?", "cm3"),
    (r"milimetros?|millimet(?:er|re)s?", "mm"), (r"centimetros?|centimet(?:er|re)s?", "cm"), (r"decimetros?", "dm"),
    (r"quilometros?|kilomet(?:er|re)s?|kilometros?", "km"), (r"metros?|met(?:er|re)s?", "m"),
    (r"por cento|percent", "%"), (r"%", "%"),
    (r"(?:mm|cm|km|m)\^?2", "*2"), (r"(?:mm|cm|m)\^?3", "*3"), (r"mm|cm|dm|km|m", "*"),
]
UNIT_RX = re.compile(r" ?(" + "|".join("(?:%s)" % p for p, _ in _SPELLED) + r")(?![a-z0-9])")


def canon_unit(raw):
    """Folded unit text -> canonical key of UNITS, or None."""
    u = fold(raw or "").strip()
    for p, c in _SPELLED:
        if re.fullmatch(p, u):
            if c.startswith("*"): u2 = u.replace("^", ""); return u2 if u2 in UNITS else None
            return c
    return None


def to_si(value, unit):
    dim, factor = UNITS[unit]
    return value * factor, SI[dim]


# ---------------------------------------------------------------- roles and elements
ROLES = {
    "area": r"area|superficie|surface",
    "thickness": r"espessura|esp\.|grossura|thickness",
    "length": r"comprimento|extensao|length",
    "width": r"largura|width",
    "height": r"altura|pe[ -]direito|height",
    "volume": r"volume",
    "waste": r"desperdicios?|margem|quebras?|perdas?|acrescimo|sobra|waste|margin|overage|extra",
}
ROLE_DIM = {"area": "L2", "thickness": "L", "length": "L", "width": "L", "height": "L", "volume": "L3", "waste": "PCT"}
ROLE_RX = re.compile(r"(?<![a-z])(?:" + "|".join("(?P<%s>%s)" % (k, v) for k, v in ROLES.items()) + r")(?![a-z])")
ELEMENTS = {"slab": r"lajes?|slabs?", "raft": r"ensoleiramentos?|radier|raft", "wall": r"paredes?|muros?|walls?",
            "floor": r"pavimentos?|floors?",
            "screed": r"betonilhas?|regularizac(?:ao|oes)|camadas? de regularizacao|screeds?|toppings?", "beam": r"vigas?|beams?", "column": r"pilar(?:es)?|columns?",
            "footing": r"sapatas?|footings?"}
ELEMENT_RX = re.compile(r"(?<![a-z])(?:" + "|".join("(?P<%s>%s)" % (k, v) for k, v in ELEMENTS.items()) + r")(?![a-z])")
_RANGE_GAP = re.compile(r"\s*(?:-|−|–|—|a|ate|to)\s*")


def quantities(text):
    """All numbers in text with unit, dimension, role and origin. Never raises."""
    text = text or ""
    f = fold(text)
    qs = []
    for m in NUMBER.finditer(text):
        sign, tok = m.group(1), m.group(2)
        start, end = (m.start(1) if sign else m.start(2)), m.end()
        value, status = parse_number(sign + tok)
        q = {"text": text[start:end], "span": [start, end], "value": value, "status": status,
             "unit": None, "dimension": None, "role": None, "role_source": None, "range": False}
        um = UNIT_RX.match(f, end)
        if um:
            unit = canon_unit(um.group(1))
            if unit:
                q.update(unit=unit, dimension=UNITS[unit][0], text=text[start:um.end()]); q["span"][1] = um.end()
        qs.append(q)
    for a, b in zip(qs, qs[1:]):            # ranges: "15-20 cm", "15 – 20 cm", "15 a 20 cm", "entre 15 e 20 cm"
        gap = f[a["span"][1]:b["span"][0]]
        signed = b["text"].startswith(("-", "−"))
        if (signed and not gap.strip()) or _RANGE_GAP.fullmatch(gap) or (gap.strip() == "e" and f[:a["span"][0]].rstrip().endswith("entre")):
            a["range"] = b["range"] = True
            if signed and b["value"] is not None: b["value"] = abs(b["value"])
    _bind_roles(f, qs)
    return qs


_CONNECTORS = re.compile(r"(?:\s|[:=~≈]|\b(?:de|da|do|dos|das|com|igual|a|e|of|is|with|equal|to|total|aprox|aproximadamente|cerca|minima|maxima|util)\b\.?)*")


def _bind_roles(f, qs):
    kws = [(m.start(), m.end(), m.lastgroup) for m in ROLE_RX.finditer(f)]
    used = set()
    for i, q in enumerate(qs):              # 1) "18 cm de espessura": keyword right after the quantity binds first
        nxt = qs[i + 1]["span"][0] if i + 1 < len(qs) else len(f)
        for j, (s, e, role) in enumerate(kws):
            if j not in used and s >= q["span"][1] and e <= nxt and re.fullmatch(r"\s*(?:de|da|do|of)\s+(?:a\s+|o\s+)?", f[q["span"][1]:s]):
                q["role"], q["role_source"] = role, "keyword_after"; used.add(j); break
    for i, q in enumerate(qs):              # 2) "espessura de 18 cm": nearest unused keyword between the previous quantity and this one
        if q["role"]: continue
        prev = qs[i - 1]["span"][1] if i else 0
        cands = [(j, k) for j, k in enumerate(kws) if j not in used and k[0] >= prev and k[1] <= q["span"][0]]
        # the keyword must be ADJACENT (only connectors in between): in "volume de betão de uma laje de 240 m2" the asked-for
        # "volume" is not the role of 240 m2; an unbound quantity then falls back to the conservative rules (or abstains)
        if cands and _CONNECTORS.fullmatch(f[cands[-1][1][1]:q["span"][0]]):
            j, (s, e, role) = cands[-1]
            q["role"], q["role_source"] = role, "keyword_before"; used.add(j)


def elements(text):
    return sorted({m.lastgroup for m in ELEMENT_RX.finditer(fold(text))})


def public(q):
    """JSON-safe view of a quantity (Decimals as strings)."""
    return {k: (str(v) if isinstance(v, Decimal) else v) for k, v in q.items()}
