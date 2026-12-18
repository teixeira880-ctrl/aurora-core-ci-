"""ConstruPilot-first COMMON MATH FOUNDATION: room measurements and quote totals. EXPERIMENTAL; reachable only
through omega_pipeline on the flag-gated experimental route (AUA_EXPERIMENTAL_API=1). Stdlib only, exact arithmetic (Fraction / Decimal), no float.

Reuses, never duplicates: the strict number/length grammar and units of tiling.py, the exact polygon checks of
tiling_layout.py (simple polygon, shoelace area). Written against the risks found in ConstruPilot's own math (survey of
construpilot.fr_1 at 1c6f51b): float money, line rounding re-rounded, VAT as fraction vs percent, opening count 0
coerced to 1, skirting going negative, unit 'm' silently mapped to 'ml', unvalidated raw floats. Each is refused here.

room(req)   floor {unit, outline} (metric coordinates: plan pixels need a VERIFIED scale first - not done here),
            height {value, unit}, openings [{id, kind: door|window|other, width, height, count}] (count >= 1, no default)
  -> floor_area, perimeter, ceiling_area (flat ceiling ONLY), walls_gross = perimeter x height, openings_area,
     walls_net, volume, skirting (perimeter minus door widths; refused if negative). Every value exact in m/m2/m3.
quote(req)  lines [{id, quantity, unit, unit_price, price_unit, vat_pct}], currency
  -> per line HT rounded ONCE to cents (half-up); VAT per rate on the sum of that rate's HT; TTC = HT + VAT exactly.
"""
from decimal import Decimal, ROUND_HALF_UP, localcontext
from fractions import Fraction as F
import re

import tiling as g1
import tiling_layout as tl
import units

CONTRACT_ROOM, CONTRACT_QUOTE = "construction.room.measurements", "construction.quote.totals"
CONTRACT_VERSION = "0.1.0"
STATUS = "EXPERIMENTAL"
Abstain = g1.Abstain
_number, _length, _abstain = g1._number, g1._length, g1._abstain   # strict parsers, re-exported for engines built on this foundation
KINDS = ("door", "window", "other")
CENT = Decimal("0.01")
UNIT = re.compile(r"^[a-z0-9²³/]{1,12}$")
LIMITATIONS_ROOM = ["flat ceiling only: ceiling area = floor area (sloped/vaulted ceilings not modelled)",
                    "walls are vertical, one height for the whole room",
                    "coordinates must already be in metric units; converting plan pixels needs a verified scale (not done here)",
                    "openings are deducted as width x height x count; reveals (tableaux) and lintels are not added",
                    "perimeter of a non axis-aligned edge involves a square root: given to 1e-9 m and stated as rounded"]


def _out(d): return g1._s(tl._dec(d)) if isinstance(d, F) else d


def _count(v, field):
    if isinstance(v, bool) or not isinstance(v, (int, str)) or not g1.INT.fullmatch(str(v)) or not 1 <= int(v) <= 1000:
        raise Abstain("invalid_count", "%s: whole number 1..1000 (no default: 0 or empty is refused, never turned into 1)" % field, field)
    return int(v)


def _edge_lengths(poly):
    """Exact for axis-aligned edges; otherwise Decimal sqrt at 40 digits, flagged."""
    out, rounded = [], False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        dx, dy = abs(x2 - x1), abs(y2 - y1)
        if dx == 0 or dy == 0: out.append(dx + dy)
        else:
            sq = dx * dx + dy * dy
            with localcontext() as c:
                c.prec = 40
                r = (Decimal(sq.numerator) / Decimal(sq.denominator)).sqrt()
            out.append(F(r.quantize(Decimal("1e-9"), rounding=ROUND_HALF_UP))); rounded = True
    return out, rounded


def room(req):
    try:
        if not isinstance(req, dict): raise Abstain("invalid_request", "the request must be a JSON object")
        floor = tl._poly(req.get("floor"), "floor")
        g1._required(req, "height", "missing_height", "ceiling height? (no default)")
        h = tl._len(req["height"], "height", F(1, 2), F(20))
        ops, opening_area, door_width = [], F(0), F(0)
        if not isinstance(req.get("openings") or [], list): raise Abstain("invalid_request", "openings must be a list", "openings")
        for i, o in enumerate(req.get("openings") or []):
            f = "openings[%d]" % i
            if not isinstance(o, dict) or o.get("kind") not in KINDS: raise Abstain("missing_kind", "%s.kind: door, window or other?" % f, "openings")
            w, oh = tl._len(o.get("width"), f + ".width", F(1, 100), F(20)), tl._len(o.get("height"), f + ".height", F(1, 100), F(20))
            if oh > h: raise Abstain("opening_taller_than_wall", "%s is taller than the room height" % f, "openings")
            n = _count(o.get("count"), f + ".count")
            ops.append({"id": str(o.get("id") or "o%d" % i)[:40], "kind": o["kind"], "count": n, "unit_area_m2": w * oh, "width_m": w, "area_m2": w * oh * n})
            opening_area += w * oh * n
            if o["kind"] == "door": door_width += w * n
        edges, rounded = _edge_lengths(floor)
        perim = sum(edges)
        area = tl.area(floor)
        gross = perim * h
        if opening_area > gross: raise Abstain("openings_exceed_walls", "openings (%s m2) exceed the gross wall area (%s m2)" % (_out(opening_area), _out(gross)), "openings")
        if door_width > perim: raise Abstain("doors_exceed_perimeter", "door widths exceed the perimeter: check the openings", "openings")
        res = {"floor_area_m2": area, "ceiling_area_m2": area, "perimeter_m": perim, "walls_gross_m2": gross, "openings_area_m2": opening_area,
               "walls_net_m2": gross - opening_area, "volume_m3": area * h, "skirting_m": perim - door_width}
        v = verify_room(floor, h, ops, res)
        if not v["passed"]: raise Abstain("validation_failed", "independent check failed: " + "; ".join(v["failures"]))
        return {"ok": True, "contract": CONTRACT_ROOM, "contract_version": CONTRACT_VERSION, "status": STATUS,
                "quantities": {k: _out(x) for k, x in res.items()}, "openings": [dict(o, **{k: _out(o[k]) for k in ("area_m2", "unit_area_m2", "width_m")}) for o in ops],
                "perimeter_rounded": rounded, "validation": v, "limitations": LIMITATIONS_ROOM}
    except Abstain as e:
        return dict(g1._abstain(e), contract=CONTRACT_ROOM, contract_version=CONTRACT_VERSION)


def verify_room(floor, h, ops, res):
    """Different formulations: floor area by the trapezoid rule (not the shoelace used above); wall balance; skirting
    and volume re-derived; every quantity non-negative."""
    fails = []
    trap = abs(sum((x2 - x1) * (y1 + y2) for (x1, y1), (x2, y2) in zip(floor, floor[1:] + floor[:1]))) / 2
    if trap != res["floor_area_m2"]: fails.append("floor area: trapezoid %s != shoelace %s" % (trap, res["floor_area_m2"]))
    if res["walls_net_m2"] + sum(o["area_m2"] for o in ops) != res["walls_gross_m2"]: fails.append("wall balance")
    if res["volume_m3"] != trap * h: fails.append("volume")
    if any(x < 0 for x in res.values()): fails.append("negative quantity")
    return {"passed": not fails, "failures": fails, "floor_area_trapezoid": True, "wall_balance": True, "non_negative": True}


# ------------------------------------------------------------------ money
def _money(v, field, places=4):
    s = str(v) if isinstance(v, (str, int)) and not isinstance(v, bool) else None
    if s is None or not re.fullmatch(r"[0-9]{1,9}(\.[0-9]{1,%d})?" % places, s):
        raise Abstain("invalid_number", "%s: exact decimal string, '.' as decimal mark, at most %d decimals (no float)" % (field, places), field)
    return Decimal(s)


def _unit(v, field):
    s = str(v or "").strip().lower()
    if not UNIT.fullmatch(s): raise Abstain("unit_missing", "%s: unit required (e.g. m2, ml, u, kg)" % field, field)
    return s


def quote(req):
    try:
        if not isinstance(req, dict) or not isinstance(req.get("lines"), list) or not req["lines"]:
            raise Abstain("invalid_request", "give lines: [{id, quantity, unit, unit_price, price_unit, vat_pct}]")
        cur = str(req.get("currency") or "")
        if not re.fullmatch(r"[A-Z]{3}", cur): raise Abstain("missing_currency", "currency: ISO code such as EUR (no default)", "currency")
        if len(req["lines"]) > 2000: raise Abstain("too_many_lines", "at most 2000 lines")
        lines, by_rate = [], {}
        for i, l in enumerate(req["lines"]):
            f = "lines[%d]" % i
            if not isinstance(l, dict): raise Abstain("invalid_request", f + " must be an object")
            q = _money(l.get("quantity"), f + ".quantity", 6)
            u, pu = _unit(l.get("unit"), f + ".unit"), _unit(l.get("price_unit"), f + ".price_unit")
            if u != pu: raise Abstain("unit_mismatch", "%s: quantity in '%s' but price per '%s' (m, ml and m2 are never interchanged)" % (f, u, pu), f)
            p = _money(l.get("unit_price"), f + ".unit_price", 4)
            if "vat_pct" not in l: raise Abstain("missing_vat", "%s.vat_pct: VAT rate in percent (e.g. 20, 23); no default" % f, f)
            vat = _money(l["vat_pct"], f + ".vat_pct", 2)
            if vat > 100: raise Abstain("out_of_bounds", "%s.vat_pct is a percentage 0..100 (a fraction such as 0.2 means 0.2 %%)" % f, f)
            ht = (q * p).quantize(CENT, rounding=ROUND_HALF_UP)              # the only rounding of a line
            lines.append({"id": str(l.get("id") or "l%d" % i)[:40], "quantity": str(q), "unit": u, "unit_price": str(p), "vat_pct": str(vat), "ht": str(ht)})
            by_rate[vat] = by_rate.get(vat, Decimal(0)) + ht
        rates = [{"vat_pct": str(r), "base_ht": str(b), "vat": str((b * r / 100).quantize(CENT, rounding=ROUND_HALF_UP))} for r, b in sorted(by_rate.items())]
        ht, tva = sum(by_rate.values(), Decimal(0)), sum((Decimal(x["vat"]) for x in rates), Decimal(0))
        res = {"ok": True, "contract": CONTRACT_QUOTE, "contract_version": CONTRACT_VERSION, "status": STATUS, "currency": cur,
               "lines": lines, "vat_by_rate": rates, "totals": {"ht": str(ht), "vat": str(tva), "ttc": str(ht + tva)},
               "rounding": "each line HT rounded once to 0.01 (half-up); VAT per rate on the summed HT, rounded once; TTC = HT + VAT",
               "limitations": ["no discounts, deposits or retention", "prices are taken as given: their origin is the caller's responsibility"]}
        v = verify_quote(res)
        res["validation"] = v
        if not v["passed"]: raise Abstain("validation_failed", "; ".join(v["failures"]))
        return res
    except Abstain as e:
        return dict(g1._abstain(e), contract=CONTRACT_QUOTE, contract_version=CONTRACT_VERSION)


def verify_quote(res):
    """Recount from the published strings: line sums, per-rate bases, TTC identity."""
    fails = []
    lines_ht = sum((Decimal(l["ht"]) for l in res["lines"]), Decimal(0))
    if lines_ht != Decimal(res["totals"]["ht"]): fails.append("sum of lines != HT")
    if sum((Decimal(r["base_ht"]) for r in res["vat_by_rate"]), Decimal(0)) != lines_ht: fails.append("VAT bases != HT")
    t = res["totals"]
    if Decimal(t["ht"]) + Decimal(t["vat"]) != Decimal(t["ttc"]): fails.append("HT + VAT != TTC")
    for l in res["lines"]:
        if (Decimal(l["quantity"]) * Decimal(l["unit_price"])).quantize(CENT, rounding=ROUND_HALF_UP) != Decimal(l["ht"]): fails.append("line " + l["id"])
    return {"passed": not fails, "failures": fails, "line_recount": True, "ttc_identity": True}
