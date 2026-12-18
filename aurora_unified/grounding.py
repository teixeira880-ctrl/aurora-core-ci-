"""Grounding check for planner tool calls (protocol v2, arm D). EXPERIMENTAL, stdlib only, deterministic.

Problem it addresses (measured in Phase IV, model_eval/tooluse/REPORT_P4.md): small planners call an engine with values the
user never gave (slope 0 deg, height "not specified"), and a WELL-FORMED invented value passes every engine, because a flat
roof or a 2.5 m height is valid. Engines cannot detect plausible inventions; this check can detect values that have no
trace in the request text.

ground(text, tool_args) -> {"grounded": bool, "ungrounded": [{"path", "value", "unit"?, "why"}], "checked": n}
A numeric value in the arguments is GROUNDED when it equals a number written in the request:
  - the same number as written (Portuguese decimal comma read by units.quantities), or
  - the same physical quantity after an exact unit conversion (270 cm == 2.7 m; 500 mm == 0.5 m), or
  - a number word (um/uma ... doze), or
  - zero, when the text states an absence ("sem ...", "nenhum", "não há") or writes 0.
Not checked (interpretation, not values): ids, kinds, methods, units, source references, the integer face counts under
"formed" (0..2 per face kind). The caller decides what to do with an ungrounded value; the intended use is: never compute,
ask the user (ask_clarification), naming the field.

Accepted without a trace (documented choices): 0 as an outline coordinate (the origin of a drawing), count 1 (a singular
element). Coordinate pairs written "(8,3)" are read as two numbers, not as 8.3.
Known limits (stated, not hidden): a value written in the text but used for the WRONG field is not detected (e.g. width and
height swapped); derived values (a sum the planner computed) are reported as ungrounded even when correct, which is the
intended behaviour (the planner must not compute); outline vertices are checked one coordinate at a time; an absence word
anywhere in the request ("sem janelas") grounds every 0 in the call (not tied to the field); a missing UNIT is not detected
(units are interpretation, not values), and an invented value that happens to equal another number of the request passes.
"""
from decimal import Decimal, InvalidOperation
import re

import units

WORDS = {"um": 1, "uma": 1, "dois": 2, "duas": 2, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7, "oito": 8,
         "nove": 9, "dez": 10, "onze": 11, "doze": 12, "unico": 1, "unica": 1, "single": 1, "one": 1, "two": 2, "three": 3}
# "no" is NOT an absence word: in Portuguese it is the contraction em+o ("no piso"), and it masked invented zeros.
ABSENCE = re.compile(r"\b(sem|nenhum|nenhuma|nao ha|nao tem|zero|without|none)\b")
PAIR = re.compile(r"\(\s*([0-9]+(?:[.][0-9]+)?)\s*[,;]\s*([0-9]+(?:[.][0-9]+)?)\s*\)|\(\s*([0-9]+(?:,[0-9]+)?)\s*;\s*([0-9]+(?:,[0-9]+)?)\s*\)")
SKIP_KEYS = {"id", "kind", "use", "method", "unit", "currency", "reference", "price_unit", "deduction_rule", "measurement_profiles", "reveals", "vertical"}
SKIP_SUBTREES = {"formed", "source"}


def _dec(v):
    if isinstance(v, bool) or not isinstance(v, (str, int)): return None
    try: return Decimal(str(v).strip())
    except (InvalidOperation, ValueError): return None


def _norm(d):
    return d.normalize() if d == d.to_integral_value() else d.normalize()


def text_numbers(text):
    """-> (set of raw Decimals, set of (dimension, SI Decimal), absence_stated)"""
    raw, si = set(), set()
    pairs = list(PAIR.finditer(text or ""))
    bare = PAIR.sub(" ", text or "")                          # "(8,3)" is a pair of coordinates, never the decimal 8.3
    for q in units.quantities(bare):
        if q.get("status") != "ok" or q.get("value") is None: continue
        raw.add(_norm(Decimal(q["value"])))
        if q.get("unit") and q.get("dimension") in ("L", "L2", "L3"):
            try: si.add((q["dimension"], _norm(Decimal(units.to_si(q["value"], q["unit"])[0]))))
            except Exception: pass
    for m in pairs:                                           # coordinate pairs "(8,3)" / "(8, 3)" / "(2.5, 4)" / "(2,5; 4)"
        for g in m.groups():
            if g is not None: raw.add(_norm(Decimal(g.replace(",", "."))))
    f = units.fold(text or "")
    for w, n in WORDS.items():
        if re.search(r"\b%s\b" % w, f): raw.add(Decimal(n))
    return raw, si, bool(ABSENCE.search(f))


def _si_of(value, unit):
    try:
        u = units.canon_unit(str(unit))
        if u is None: return None
        dim = units.UNITS[u][0]
        return dim, _norm(Decimal(units.to_si(value, u)[0]))
    except Exception:
        return None


def ground(text, args):
    raw, si, absence = text_numbers(text)
    out, n = [], [0]

    def ok(v, unit=None, key=None, outline=False):
        v = _norm(v)
        if outline and v == 0: return True                    # the origin of a drawn outline is a choice, not a user value
        if key == "count" and v == 1: return True             # a singular element ("laje de 5 m por 4 m") is one element
        if v == 0 and (absence or Decimal(0) in raw): return True
        if v in raw: return True
        if unit is not None:
            s = _si_of(v, unit)
            if s is not None and s in si: return True
        return False

    def walk(x, path, unit_ctx=None, key=None):
        if isinstance(x, dict):
            if "value" in x and not isinstance(x["value"], (dict, list)):
                d = _dec(x["value"]); n[0] += 1
                if d is None: out.append({"path": path + ".value", "value": x["value"], "why": "not a number"})
                elif not ok(d, x.get("unit")): out.append({"path": path + ".value", "value": x["value"], "unit": x.get("unit"), "why": "not in the request"})
            for k, v in x.items():
                if k == "value" or k in SKIP_KEYS or k in SKIP_SUBTREES: continue
                walk(v, "%s.%s" % (path, k), x.get("unit") if k == "outline" else None, k)
        elif isinstance(x, list):
            for i, v in enumerate(x): walk(v, "%s[%d]" % (path, i), unit_ctx, key)
        else:
            d = _dec(x)
            if d is None: return
            n[0] += 1
            if not ok(d, unit_ctx, key, outline=key == "outline"): out.append({"path": path, "value": x, "why": "not in the request"})

    walk(args, "$")
    return {"grounded": not out, "ungrounded": out, "checked": n[0]}
