"""Ceramic tiling quantities: AREA-BASED ESTIMATE. Deterministic, stdlib only, no I/O. EXPERIMENTAL.

Not wired to any route, scope, SPEC row or ledger record (Omega phase II, first increment). Wiring follows
docs/engineering/phase2/WORKLOAD_ISOLATION.md §3 (pure short engine -> POST /v1/compute/<name>, class "compute") once
Gate B is approved and Stage F opens.

What it computes, from TYPED input (never from free text):
  net area      = sum over surfaces of (a x b - sum of the openings listed for that surface)
  module        = (tile_a + joint) x (tile_b + joint)               one tile plus one joint, straight grid layout
  pieces        = ceil(net area x (1 + waste/100) / module)         ONE rounding, on the total
  boxes         = ceil(pieces / pieces_per_box)
  purchased     = boxes x pieces_per_box x tile_a x tile_b
What it does NOT model: cut layout, per-row/per-surface cut losses, pattern matching, skirting, adhesive, grout, slope.
"pieces_without_waste" is therefore a LOWER BOUND that assumes every offcut is reused. The waste percentage is the
user's allowance for cut loss and breakage; the engine does not check that it is sufficient for the surfaces given.
It is REQUIRED: there is no default for waste, joint, layout or box size.

Rules:
- every number is an exact decimal string (or int) in a strict ASCII grammar: no sign, exponent, grouping, comma or
  underscore ("1,240" is refused, never guessed); values are Decimal, never float;
- every length carries an explicit unit of dimension L (units.py table); a unit is never assumed;
- anything missing, ambiguous, out of the hard bounds or geometrically impossible ABSTAINS with a reason and a question;
- heuristic bands (BANDS) only produce warnings: they are Aurora heuristics, not a standard;
- the result is checked by verify(), an independent formulation (Fraction arithmetic, its own unit table, a shoelace
  area and inequality invariants instead of recomputing the same expression). A failed check abstains.
"""
import json, re, sys, unicodedata
from decimal import Decimal, Inexact, localcontext
from fractions import Fraction

import units

CONTRACT = "construction.tiling.area_estimate"
CONTRACT_VERSION = "1.0.1"
METHOD = "area_based_estimate"
STATUS = "EXPERIMENTAL"

NUM = re.compile(r"[0-9]{1,9}(?:\.[0-9]{1,6})?")       # strict, F18-style: bounded length, ASCII only
INT = re.compile(r"[0-9]{1,6}")
LAYOUTS = {"straight"}                                 # grid square to the edges; diagonal/herringbone/... abstain
KINDS = {"floor", "wall"}
MAX_SURFACES, MAX_OPENINGS = 200, 50
# Hard contract bounds (reject): SI metres, percent, pieces. Not plausibility.
HARD = {"surface_side": (Decimal("0.001"), Decimal("1000")), "tile_side": (Decimal("0.001"), Decimal("5")),
        "joint": (Decimal("0"), Decimal("0.05")), "waste_pct": (Decimal("0"), Decimal("100")), "pieces_per_box": (1, 10000)}
# Heuristic bands (warn only). Aurora heuristics, NOT a standard or regulation.
BANDS = [("tiling.tile.side", "tile_side", Decimal("0.02"), Decimal("1.8"), "tile/slab side outside 2 cm - 1.8 m is unusual: check mm/cm/m"),
         ("tiling.joint", "joint", Decimal("0.001"), Decimal("0.02"), "joint outside 1-20 mm is unusual (0 means no joint at all)"),
         ("tiling.waste", "waste_pct", Decimal("0"), Decimal("25"), "waste above 25 % deserves a check"),
         ("tiling.surface.side", "surface_side", Decimal("0.05"), Decimal("100"), "single surface side outside 5 cm - 100 m is unusual")]
BASIS = "Aurora heuristic band (not a standard or regulation)"
LIMITATIONS = ["area-based estimate: pieces_without_waste is a lower bound that assumes every offcut is reused; cut layout and "
               "per-surface cut losses are not modelled",
               "the waste percentage is the user's allowance for cuts and breakage; the engine does not check that it is sufficient",
               "openings are deducted only when listed; their position and overlap are not checked",
               "no adhesive, grout, skirting, trims or labour",
               "not a professional take-off; regulatory conformity and professional approval: not_assessed"]


class Abstain(Exception):
    def __init__(self, reason, message, field=None):
        super().__init__(message); self.reason, self.message, self.field = reason, message, field


def _s(d):
    """Decimal -> plain positional string (never scientific notation)."""
    return format(d, "f")


def _abstain(e):
    out = {"ok": False, "reason": e.reason, "message": e.message, "contract": CONTRACT, "contract_version": CONTRACT_VERSION}
    if e.field: out["field"] = e.field
    return out


def _number(v, field):
    if isinstance(v, bool) or not isinstance(v, (str, int)):
        raise Abstain("invalid_number", "%s: give the number as an exact decimal string such as '4.25' (no float)" % field, field)
    s = str(v)
    if not NUM.fullmatch(s):
        raise Abstain("invalid_number", "%s: '%s' is not accepted; use digits with '.' as the decimal mark, at most 6 decimals, "
                      "no sign, comma, exponent or grouping" % (field, s[:40]), field)
    return Decimal(s)


def _length(q, field):
    """{'value': '4.20', 'unit': 'm'} -> (SI metres Decimal, provenance dict)."""
    if not isinstance(q, dict) or "value" not in q:
        raise Abstain("missing_value", "%s: missing {value, unit}" % field, field)
    if not q.get("unit"):
        raise Abstain("unit_missing", "%s: which unit (mm, cm, m)? A unit is never assumed" % field, field)
    unit = units.canon_unit(str(q["unit"]))
    if unit is None:
        raise Abstain("unit_unknown", "%s: unit '%s' not recognised" % (field, str(q["unit"])[:20]), field)
    if units.UNITS[unit][0] != "L":
        raise Abstain("wrong_dimension", "%s: '%s' is not a length" % (field, unit), field)
    v = _number(q["value"], field)
    si, _ = units.to_si(v, unit)
    return si, {"field": field, "value": _s(v), "unit": unit, "si_value": _s(si), "si_unit": "m",
                "conversion": "%s %s x %s = %s m" % (v, unit, units.UNITS[unit][1], si)}


def _bounded(name, v, field):
    lo, hi = HARD[name]
    if not (lo <= v <= hi):
        raise Abstain("out_of_bounds", "%s = %s outside the contract bounds [%s, %s]" % (field, v, lo, hi), field)


def _required(req, key, reason, question):
    if key not in req or req[key] in (None, ""):
        raise Abstain(reason, question, key)
    return req[key]


def _ceil_div(n, d):
    """Exact ceiling of n / d for non-negative Decimals (Decimal integer division is exact)."""
    q, r = divmod(n, d)
    return int(q) + (1 if r else 0)


def estimate(req):
    """Typed request -> result dict (ok True) or abstention (ok False). Never raises on bad input."""
    try:
        return _estimate(req)
    except Abstain as e:
        return _abstain(e)


def _estimate(req):
    if not isinstance(req, dict): raise Abstain("invalid_request", "the request must be a JSON object")
    layout = _required(req, "layout", "missing_layout", "which layout? only 'straight' (grid square to the edges) is supported")
    if layout not in LAYOUTS:
        raise Abstain("unsupported_layout", "layout '%s' is not supported by this estimate (only 'straight')" % str(layout)[:30], "layout")
    tile = _required(req, "tile", "missing_tile", "tile size? give tile.a and tile.b with units")
    joint_q = _required(req, "joint", "missing_joint", "joint width? give {value, unit}, e.g. {'value': '3', 'unit': 'mm'}; 0 only if there is truly no joint")
    waste_v = _required(req, "waste_pct", "missing_waste", "waste percentage? it covers cuts and breakage and is never assumed")
    ppb_v = _required(req, "pieces_per_box", "missing_pieces_per_box", "pieces per box? read it from the product sheet")
    surfaces = _required(req, "surfaces", "missing_surfaces", "which surfaces? give each surface's two sides with units")
    if not isinstance(surfaces, list) or not surfaces:
        raise Abstain("missing_surfaces", "surfaces must be a non-empty list", "surfaces")
    if len(surfaces) > MAX_SURFACES: raise Abstain("too_many_surfaces", "at most %d surfaces per request" % MAX_SURFACES, "surfaces")
    if not isinstance(tile, dict): raise Abstain("missing_tile", "tile must be {a, b}", "tile")

    prov, sides = [], {"tile_side": [], "joint": [], "surface_side": [], "waste_pct": []}
    ta, p = _length(tile.get("a"), "tile.a"); prov.append(p)
    tb, p = _length(tile.get("b"), "tile.b"); prov.append(p)
    for v, f in ((ta, "tile.a"), (tb, "tile.b")):
        _bounded("tile_side", v, f); sides["tile_side"].append((v, f))
    j, p = _length(joint_q, "joint"); prov.append(p)
    _bounded("joint", j, "joint"); sides["joint"].append((j, "joint"))
    w = _number(waste_v, "waste_pct"); _bounded("waste_pct", w, "waste_pct"); sides["waste_pct"].append((w, "waste_pct"))
    if isinstance(ppb_v, bool) or not isinstance(ppb_v, (str, int)) or not INT.fullmatch(str(ppb_v)):
        raise Abstain("invalid_number", "pieces_per_box must be a whole number", "pieces_per_box")
    ppb = int(str(ppb_v))
    lo, hi = HARD["pieces_per_box"]
    if not lo <= ppb <= hi: raise Abstain("out_of_bounds", "pieces_per_box outside [%d, %d]" % (lo, hi), "pieces_per_box")

    with localcontext() as ctx:
        ctx.prec = 60; ctx.traps[Inexact] = True        # every product below must be exact; an inexact one raises
        out_s, total = [], Decimal(0)
        seen = set()
        for i, s in enumerate(surfaces):
            if not isinstance(s, dict): raise Abstain("invalid_request", "surfaces[%d] must be an object" % i, "surfaces[%d]" % i)
            sid = str(s.get("id") or "surface-%d" % (i + 1))[:60]
            if sid in seen: raise Abstain("invalid_request", "duplicate surface id '%s'" % sid, "surfaces[%d].id" % i)
            seen.add(sid)
            kind = s.get("kind")
            if kind not in KINDS: raise Abstain("missing_kind", "surfaces[%d].kind must be 'floor' or 'wall'" % i, "surfaces[%d].kind" % i)
            a, p = _length(s.get("a"), "%s.a" % sid); prov.append(p)
            b, p = _length(s.get("b"), "%s.b" % sid); prov.append(p)
            for v, f in ((a, "%s.a" % sid), (b, "%s.b" % sid)):
                _bounded("surface_side", v, f); sides["surface_side"].append((v, f))
            gross = a * b
            ops = s.get("openings") or []
            if not isinstance(ops, list) or len(ops) > MAX_OPENINGS:
                raise Abstain("invalid_request", "%s.openings must be a list of at most %d" % (sid, MAX_OPENINGS), "%s.openings" % sid)
            ded, op_out = Decimal(0), []
            for k, o in enumerate(ops):
                oid = "%s.openings[%d]" % (sid, k)
                if not isinstance(o, dict): raise Abstain("invalid_request", "%s must be an object" % oid, oid)
                oa, p = _length(o.get("a"), oid + ".a"); prov.append(p)
                ob, p = _length(o.get("b"), oid + ".b"); prov.append(p)
                if oa <= 0 or ob <= 0: raise Abstain("non_positive", "%s has a zero side" % oid, oid)
                if not ((oa <= a and ob <= b) or (oa <= b and ob <= a)):
                    raise Abstain("opening_larger_than_surface", "%s does not fit inside %s" % (oid, sid), oid)
                ded += oa * ob; op_out.append({"id": str(o.get("id") or oid)[:60], "area_m2": _s(oa * ob)})
            if ded >= gross:
                raise Abstain("openings_exceed_surface", "openings of %s (%s m2) leave nothing to tile (%s m2)" % (sid, ded, gross), sid)
            net = gross - ded
            total += net
            out_s.append({"id": sid, "kind": kind, "gross_m2": _s(gross), "openings_m2": _s(ded), "net_m2": _s(net), "openings": op_out})

        module = (ta + j) * (tb + j)
        tile_area = ta * tb
        need = total * (100 + w)                     # x100 kept in the denominator: stays exact
        pieces = _ceil_div(need, module * 100)
        pieces_nw = _ceil_div(total, module)
        boxes = -(-pieces // ppb)
        purchased = Decimal(boxes * ppb) * tile_area

    warnings = []
    for rid, key, lo, hi, why in BANDS:
        for v, f in sides[key]:
            if not lo <= v <= hi:
                warnings.append({"rule_id": rid, "field": f, "value": _s(v), "expected_range": [_s(lo), _s(hi)], "basis": BASIS, "rationale": why})
    res = {"ok": True, "contract": CONTRACT, "contract_version": CONTRACT_VERSION, "method": METHOD, "status": STATUS,
           "deterministic": True, "layout": layout,
           "surfaces": out_s, "net_area_m2": _s(total), "tile_area_m2": _s(tile_area), "module_area_m2": _s(module),
           "waste_pct": _s(w), "pieces_without_waste": pieces_nw, "pieces": pieces, "pieces_per_box": ppb, "boxes": boxes,
           "purchased_area_m2": _s(purchased), "inputs": prov, "warnings": warnings, "limitations": LIMITATIONS,
           "levels": {"mathematical": "checked", "dimensional": "checked", "plausibility": "warnings" if warnings else "within_bands",
                      "regulatory": "not_assessed", "professional_approval": "not_assessed"}}
    v = verify(req, res)
    res["validation"] = v
    if not v["ok"]:
        raise Abstain("validation_failed", "independent validation failed: %s" % ", ".join(c["check"] for c in v["checks"] if not c["ok"]))
    return res


# ------------------------------------------------------------------ independent validator
_F = {"mm": Fraction(1, 1000), "cm": Fraction(1, 100), "dm": Fraction(1, 10), "m": Fraction(1), "km": Fraction(1000)}


def _flen(q):
    """Own conversion: strict string -> Fraction, own unit table (only the plain length units; anything else -> None)."""
    u = "".join(ch for ch in unicodedata.normalize("NFKD", str(q["unit"]).strip().lower()) if not unicodedata.combining(ch))
    for rx, canon in ((r"mil+imet(?:er|re|ro)s?", "mm"), (r"centimet(?:er|re|ro)s?", "cm"), (r"decimet(?:er|re|ro)s?", "dm"),
                      (r"(?:quilo|kilo)met(?:er|re|ro)s?", "km"), (r"met(?:er|re|ro)s?", "m")):
        if re.fullmatch(rx, u): u = canon; break
    if u not in _F or not NUM.fullmatch(str(q["value"])): return None
    return Fraction(str(q["value"])) * _F[u]


def _shoelace(pts):
    s = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(pts, pts[1:] + pts[:1]))
    return abs(s) / 2


def verify(req, res):
    """Checks a result against the request with a different formulation. Returns {ok, checks:[{check, ok}]}.
    Lengths whose unit is outside the validator's own table (e.g. spelled 'square metre' variants) make it ok=False:
    an unverifiable result is never reported as verified."""
    checks = []
    def c(name, cond): checks.append({"check": name, "ok": bool(cond)})
    try:
        ta, tb, j = _flen(req["tile"]["a"]), _flen(req["tile"]["b"]), _flen(req["joint"])
        if None in (ta, tb, j): raise ValueError("unit outside the validator table")
        w = Fraction(str(req["waste_pct"])); ppb = int(str(req["pieces_per_box"]))
        gross_sum, open_sum, per_surface = Fraction(0), Fraction(0), []
        for s in req["surfaces"]:
            a, b = _flen(s["a"]), _flen(s["b"])
            if None in (a, b): raise ValueError("unit outside the validator table")
            g = _shoelace([(0, 0), (a, 0), (a, b), (0, b)])
            o = Fraction(0)
            for op in s.get("openings") or []:
                oa, ob = _flen(op["a"]), _flen(op["b"])
                if None in (oa, ob): raise ValueError("unit outside the validator table")
                o += _shoelace([(0, 0), (oa, 0), (oa, ob), (0, ob)])
            gross_sum += g; open_sum += o; per_surface.append(g - o)
        net = gross_sum - open_sum                                   # aggregated differently from the engine
        c("net_area_matches", net == Fraction(res["net_area_m2"]) and net == sum(per_surface))
        c("per_surface_net_matches", [Fraction(x["net_m2"]) for x in res["surfaces"]] == per_surface)
        c("net_area_positive", net > 0)
        module = (ta + j) * (tb + j)
        need = net * (1 + w / 100)
        n = res["pieces"]
        c("pieces_cover_need", n * module >= need)
        c("pieces_minimal", (n - 1) * module < need)
        n0 = res["pieces_without_waste"]
        c("pieces_without_waste_minimal", n0 * module >= net and (n0 - 1) * module < net)
        c("waste_never_reduces", n >= n0)
        bx = res["boxes"]
        c("boxes_cover_pieces", bx * ppb >= n and (bx - 1) * ppb < n)
        c("purchased_area_matches", Fraction(res["purchased_area_m2"]) == bx * ppb * ta * tb)
        c("tile_area_le_module", ta * tb <= module)
    except (KeyError, TypeError, ValueError, ZeroDivisionError) as e:
        checks.append({"check": "validator_could_not_run: %s" % str(e)[:80], "ok": False})
    return {"ok": bool(checks) and all(x["ok"] for x in checks), "method": "Fraction arithmetic, own unit table, shoelace areas, inequality invariants",
            "checks": checks}


if __name__ == "__main__":       # python tiling.py < request.json
    json.dump(estimate(json.load(sys.stdin)), sys.stdout, indent=1, ensure_ascii=False); print()
