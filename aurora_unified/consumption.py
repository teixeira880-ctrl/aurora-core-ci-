"""Coverings consumption - ONE generic engine for products applied per surface or per length (paint, primer, plaster,
render, bagged screed, adhesive, sealant, membrane, insulation boards, skirting...). EXPERIMENTAL; reachable only through
omega_pipeline on the flag-gated experimental route. Stdlib only, exact Fractions.

Composite capability "construction.coverings.consumption", verified as a whole: room geometry (construction_math.room)
-> target quantity per layer (with an EXPLICIT opening deduction rule) -> consumption -> waste -> packaging -> optional
priced lines (construction_math.quote). One execution, so no non-authorised upstream result is ever chained.

Nothing is built in: no yield, density, coverage, waste, coats or deduction threshold has a default. Every product figure
comes in with its source; every output value carries the WEAKEST evidence class of its inputs (evidence.py).

Formulas (per layer):
  target    floor | ceiling (flat, = floor) | walls (gross minus openings by rule) | skirting (perimeter minus door widths)
  base      = target x rate x coats                         rate_basis per_m2 (target m2) or per_m (target m)
            rate declared as consumption (<qty>/m2, <qty>/m) or as coverage (m2/<qty>, m/<qty>): coverage -> rate = 1/value, exact
            = target x rate x coats x thickness_mm          rate_basis per_m2_per_mm (e.g. kg/m2/mm for mortars, screeds)
  with_waste= base x (1 + waste_pct / 100)                  waste_pct explicit ("0" allowed)
  packs     = ceil(with_waste / pack.size)                  pack.unit must equal the product unit
  order     = packs x pack.size
Targets: the room's floor | ceiling | walls | skirting, and/or DECLARED surfaces ("surface:<id>"): an area (gross_m2,
optional openings) or a length, each with its own source (facades, roof planes, partitions, linear joints...).
Opening deductions (room walls and area surfaces with openings) follow measurement_rules: an inline rule, a supplied
profile or a context with a methodology - never a default. One request-level rule; a surface may carry its own.
0.3.0: product.sheet {unit: u|rolo, width, length, side_lap, end_lap, source} instead of rate: coverage per sheet/roll
       = (width - side_lap) x (length - end_lap), declared laps (0 allowed, never assumed); rate = 1/coverage, exact.
       Membranes in rolls, insulation boards, plasterboard sheets, cladding panels.
0.2.0: deduction_rule "threshold" string + threshold_m2 (0.1.0, implicitly exclusive / per opening) is no longer accepted.
"""
import math, re
from decimal import Decimal, localcontext
from fractions import Fraction as F

import construction_math as cm
import evidence
import measurement_rules as mr


CONTRACT = "construction.coverings.consumption"
CONTRACT_VERSION = "0.3.0"
STATUS = "EXPERIMENTAL"
Abstain = cm.Abstain
ROOM_TARGETS = {"floor": "m2", "ceiling": "m2", "walls": "m2", "skirting": "m"}
BASES = {"per_m2": "m2", "per_m2_per_mm": "m2", "per_m": "m"}
MAX_SURFACES = 50
QTY_UNIT = re.compile(r"^(l|kg|m2|m|u|m3|rolo|saco)$")
MAX_LAYERS = 30
LIMITATIONS = cm.LIMITATIONS_ROOM + [
    "consumption = declared rate x quantity: substrate absorption, texture and application method are in the declared rate, not modelled",
    "ceiling target assumes a flat ceiling equal to the floor area",
    "skirting deducts door widths only; other interruptions must be modelled by the caller"]


def _q(v, field, lo=F(0), hi=F(10 ** 6)):
    x = F(cm._number(v, field))
    if not lo <= x <= hi: raise Abstain("out_of_bounds", "%s outside [%s, %s]" % (field, lo, hi), field)
    return x


def _exact(x):
    """Decimal string when exact at 6 places, otherwise the exact fraction 'p/q' (never a silently rounded figure)."""
    s = cm._out(x)
    return s if F(s) == x else "%d/%d" % (x.numerator, x.denominator)


def _sheet(sh, f):
    if not isinstance(sh, dict): raise Abstain("invalid_request", f + ".sheet must be an object", f)
    u = str(sh.get("unit") or "").strip().lower()
    if u not in ("u", "rolo"): raise Abstain("unit_unknown", f + ".sheet.unit: u (boards, panels) | rolo (rolls)", f)
    dims = {}
    for key in ("width", "length", "side_lap", "end_lap"):
        if key not in sh: raise Abstain("missing_" + key, "%s.sheet.%s required (laps: 0 if butt-jointed; never assumed)" % (f, key), f)
        dims[key] = F(cm._length(sh[key], "%s.sheet.%s" % (f, key))[0])
    w, l = dims["width"] - dims["side_lap"], dims["length"] - dims["end_lap"]
    if not (F(1, 100) <= dims["width"] <= 10 and F(1, 100) <= dims["length"] <= 500) or w <= 0 or l <= 0:
        raise Abstain("out_of_bounds", f + ".sheet: dimensions out of range or laps not smaller than the sheet", f)
    cov = w * l
    return 1 / cov, u, "per_m2", "sheet_coverage", cov, {k: cm._out(v) for k, v in dims.items()}


def _rate(prod, f):
    if prod.get("sheet") is not None:
        if prod.get("rate") is not None: raise Abstain("invalid_request", f + ": give rate OR sheet, not both", f)
        return _sheet(prod["sheet"], f)[:5]
    r = prod.get("rate")
    if not isinstance(r, dict) or "value" not in r or not r.get("unit"):
        raise Abstain("missing_rate", "%s.rate: {value, unit} from the product's documentation (no default yield)" % f, f)
    unit = str(r["unit"]).strip().lower()
    m = re.fullmatch(r"([a-z0-9]+)/(m2|m)(/mm)?", unit)
    c = re.fullmatch(r"(m2|m)/([a-z0-9]+)", unit)
    if m and QTY_UNIT.match(m.group(1)):                                 # consumption form: <qty> per m2 / m (/mm)
        basis = {"m2": "per_m2", "m": "per_m"}[m.group(2)] + ("_per_mm" if m.group(3) else "")
        if basis == "per_m_per_mm": raise Abstain("unit_unknown", "%s.rate.unit: per metre per mm is not supported" % f, f)
        v = _q(r["value"], f + ".rate.value", F(0), F(10 ** 5))
        return v, m.group(1), basis, "consumption", v
    if c and QTY_UNIT.match(c.group(2)) and c.group(2) not in ("m", "m2"):  # coverage form (m2 per litre, ...): rate = 1 / value, exact
        v = _q(r["value"], f + ".rate.value", F(1, 10 ** 6), F(10 ** 6))
        return 1 / v, c.group(2), {"m2": "per_m2", "m": "per_m"}[c.group(1)], "coverage", v
    raise Abstain("unit_unknown", "%s.rate.unit %r: use <qty>/m2, <qty>/m2/mm, <qty>/m or a coverage m2/<qty>, m/<qty>" % (f, unit[:20]), f)


def _layer(L, i, targets):
    f = "layers[%d]" % i
    if not isinstance(L, dict): raise Abstain("invalid_request", f + " must be an object", f)
    tgt = L.get("target")
    if tgt not in targets: raise Abstain("missing_target", "%s.target %r: one of %s" % (f, str(tgt)[:60], sorted(targets)), f)
    T = targets[tgt]
    prod = L.get("product") or {}
    rate, qunit, basis, form, declared = _rate(prod, f + ".product")
    if BASES[basis] != T["unit"]: raise Abstain("unit_mismatch", "%s: rate per %s cannot apply to %s (%s)" % (f, BASES[basis], tgt, T["unit"]), f)
    if "coats" not in prod: raise Abstain("missing_coats", "%s.product.coats: number of coats/layers (no default; 1 for single application)" % f, f)
    coats = cm._count(prod["coats"], f + ".product.coats")
    thick = None
    if basis == "per_m2_per_mm":
        if "thickness" not in prod: raise Abstain("missing_thickness", "%s.product.thickness: required by a per-mm rate" % f, f)
        thick = cm._length(prod["thickness"], f + ".product.thickness")[0]
        thick = F(thick) * 1000                                         # mm
        if not F(0) < thick <= 500: raise Abstain("out_of_bounds", f + ".product.thickness outside (0, 500] mm", f)
    if "waste_pct" not in L: raise Abstain("missing_waste", "%s.waste_pct: explicit waste percentage ('0' if none); never assumed" % f, f)
    waste = _q(L["waste_pct"], f + ".waste_pct", F(0), F(100))
    pk = prod.get("pack")
    if not isinstance(pk, dict) or "size" not in pk or not pk.get("unit"): raise Abstain("missing_pack", "%s.product.pack: {size, unit}" % f, f)
    if str(pk["unit"]).strip().lower() != qunit: raise Abstain("unit_mismatch", "%s: pack in %r but rate in %r" % (f, pk["unit"], qunit), f)
    size = _q(pk["size"], f + ".product.pack.size", F(1, 10 ** 6), F(10 ** 5))
    if size == 0: raise Abstain("out_of_bounds", f + ".product.pack.size must be > 0", f)

    target = T["quantity"]
    base = target * rate * coats * (thick if thick is not None else 1)
    with_waste = base * (100 + waste) / 100
    packs = -(-with_waste // size)
    rate_class = evidence.value_class(prod.get("source"))
    waste_class = evidence.value_class(L.get("waste_source")) if L.get("waste_source") else "estimated"
    basis_cls = [T["class"], rate_class] + ([waste_class] if waste else [])
    out = {"id": str(L.get("id") or "layer%d" % i)[:40], "target": tgt, "product": str(prod.get("name") or "")[:80],
           "target_quantity": cm._out(target), "target_unit": T["unit"], "deduction": T["deduction"],
           "declared_rate": {"value": _exact(declared), "unit": str(prod["rate"]["unit"]).strip().lower() if form != "sheet_coverage" else "m2/" + qunit, "form": form,
                             **({"sheet": _sheet(prod["sheet"], f + ".product")[5]} if form == "sheet_coverage" else {})},
           "rate": cm._out(rate), "rate_unit": "%s/%s%s" % (qunit, BASES[basis], "/mm" if thick is not None else ""), "coats": coats,
           "thickness_mm": cm._out(thick) if thick is not None else None, "waste_pct": cm._out(waste),
           "base_quantity": cm._out(base), "with_waste": cm._out(with_waste), "unit": qunit,
           "packs": int(packs), "pack_size": cm._out(size), "order_quantity": cm._out(packs * size),
           "evidence": {"target": T["class"], "rate": rate_class,
                        "waste": waste_class if waste else None, "result_basis": evidence.weakest(basis_cls)},
           "formula": "%s x %s x %d%s x (1 + %s%%) = %s %s -> %d x %s" % (cm._out(target), cm._out(rate), coats,
                                                                       " x %s mm" % cm._out(thick) if thick is not None else "",
                                                                       cm._out(waste), cm._out(with_waste), qunit, packs, cm._out(size))}
    return out, {"target": target, "rate": rate, "coats": coats, "thick": thick, "waste": waste, "size": size, "packs": packs, "with_waste": with_waste}


def _list(v, field, mx):
    if v is None: return []
    if not isinstance(v, list) or len(v) > mx: raise Abstain("invalid_request", "%s must be a list of at most %d" % (field, mx), field)
    return v


def _deducted(name, gross, ops, ops_out, spec, req, base_class):
    """Gross area minus openings by the resolved rule; the rule's evidence enters the class only when something is deducted."""
    if not ops:
        return {"quantity": gross, "unit": "m2", "class": base_class, "deduction": None, "_ded": None}
    res = mr.resolve(spec, req.get("measurement_profiles"), "deduction_rule" if name == "walls" else name + ".deduction_rule")
    d, rows = mr.deduct(res["rule"], ops)
    if d > gross: raise Abstain("openings_exceed_surface", "%s: deducted openings exceed the gross area" % name, name)
    info = {"rule": mr.published(res["rule"]), "how": res["how"], "profile_id": res["profile_id"], "rule_evidence": res["evidence_class"],
            "gross_m2": cm._out(gross), "deducted_m2": cm._out(d), "rows": [{k: (cm._out(v) if isinstance(v, F) else v) for k, v in r.items()} for r in rows]}
    cls = evidence.weakest([base_class, res["evidence_class"]]) if d else base_class
    return {"quantity": gross - d, "unit": "m2", "class": cls, "deduction": info,
            "_ded": {"gross": cm._out(gross), "openings": [{"unit_area_m2": o["unit_area_m2"], "count": o["count"]} for o in ops_out]}}


def _surface(s, j, req):
    f = "surfaces[%d]" % j
    if not isinstance(s, dict) or not str(s.get("id") or "").strip(): raise Abstain("invalid_request", f + ": {id, kind area|length, ...}", f)
    key = "surface:" + str(s["id"])[:40]
    cls = evidence.value_class(s.get("source"))
    if s.get("kind") == "length":
        if "length" not in s: raise Abstain("missing_length", f + ".length {value, unit} required", f)
        ln = F(cm._length(s["length"], f + ".length")[0])
        if not F(0) < ln <= 10 ** 5: raise Abstain("out_of_bounds", f + ".length outside (0, 100000] m", f)
        if s.get("openings"): raise Abstain("invalid_request", f + ": openings apply to area surfaces only", f)
        return key, {"quantity": ln, "unit": "m", "class": cls, "deduction": None, "_ded": None}
    if s.get("kind") != "area": raise Abstain("missing_kind", f + ".kind: area or length?", f)
    if "gross_m2" not in s: raise Abstain("missing_area", f + ".gross_m2 required (declared, with source)", f)
    gross = _q(s["gross_m2"], f + ".gross_m2", F(0), F(10 ** 6))
    ops, ops_out = [], []
    for i, o in enumerate(_list(s.get("openings"), f + ".openings", 500)):
        g = "%s.openings[%d]" % (f, i)
        if not isinstance(o, dict): raise Abstain("invalid_request", g + " must be an object", g)
        w, h = F(cm._length(o.get("width"), g + ".width")[0]), F(cm._length(o.get("height"), g + ".height")[0])
        if not (F(0) < w <= 100 and F(0) < h <= 100): raise Abstain("out_of_bounds", g + ": width/height outside (0, 100] m", g)
        n = cm._count(o.get("count"), g + ".count")
        oid = str(o.get("id") or "o%d" % i)[:40]
        ops.append({"id": oid, "unit_area_m2": w * h, "count": n}); ops_out.append({"id": oid, "unit_area_m2": cm._out(w * h), "count": n})
    spec = s["deduction_rule"] if "deduction_rule" in s else req.get("deduction_rule")
    return key, _deducted(key, gross, ops, ops_out, spec, req, cls)


def declared_surface(s, req, j=0):
    """Public: a declared area/length surface (with openings deducted by the resolved rule) for other engines."""
    return _surface(s, j, req)


def compute(req):
    try:
        if not isinstance(req, dict): raise Abstain("invalid_request", "the request must be a JSON object")
        layers = req.get("layers")
        if not isinstance(layers, list) or not 1 <= len(layers) <= MAX_LAYERS: raise Abstain("missing_layers", "layers: 1..%d products to quantify" % MAX_LAYERS, "layers")
        if "threshold_m2" in req or req.get("deduction_rule") == "threshold":
            raise Abstain("incomplete_deduction_rule", "deduction_rule must be an object {mode: threshold, threshold_m2, comparison gt|ge, basis per_opening|total, deduct whole|excess} (0.2.0)", "deduction_rule")
        used = {L.get("target") for L in layers if isinstance(L, dict)}
        room, targets = None, {}
        if req.get("room") is not None or used & set(ROOM_TARGETS):
            room = cm.room(req.get("room"))
            if not room.get("ok"):
                return dict(room, contract=CONTRACT, contract_version=CONTRACT_VERSION, stage="room")
            rq = {k: F(Decimal(v)) for k, v in room["quantities"].items()}
            room_class = evidence.value_class(req.get("room_source"))
            for k, key in (("floor", "floor_area_m2"), ("ceiling", "ceiling_area_m2"), ("skirting", "skirting_m")):
                targets[k] = {"quantity": rq[key], "unit": ROOM_TARGETS[k], "class": room_class, "deduction": None, "_ded": None}
            if "walls" in used:
                ops = [{"id": o["id"], "unit_area_m2": F(Decimal(o["unit_area_m2"])), "count": o["count"]} for o in room["openings"]]
                targets["walls"] = _deducted("walls", rq["walls_gross_m2"], ops, room["openings"], req.get("deduction_rule"), req, room_class)
        for j, s in enumerate(_list(req.get("surfaces"), "surfaces", MAX_SURFACES)):
            key, t = _surface(s, j, req)
            if key in targets: raise Abstain("duplicate_surface_id", "surface ids must be unique", "surfaces")
            targets[key] = t
        ids = [str(L.get("id")) for L in layers if isinstance(L, dict) and L.get("id") is not None]
        if len(ids) != len(set(ids)): raise Abstain("duplicate_layer_id", "layer ids must be unique (pricing and traceability use them)", "layers")
        rows, raw = [], []
        for i, L in enumerate(layers):
            r, x = _layer(L, i, targets); rows.append(r); raw.append(x)
        res = {"ok": True, "contract": CONTRACT, "contract_version": CONTRACT_VERSION, "status": STATUS, "room": room,
               "surfaces": {k: {"quantity": cm._out(t["quantity"]), "unit": t["unit"], "evidence": t["class"], "deduction": t["deduction"]}
                            for k, t in targets.items() if k.startswith("surface:")}, "layers": rows,
               "evidence_basis": evidence.weakest([r["evidence"]["result_basis"] for r in rows]), "limitations": LIMITATIONS}
        if req.get("pricing") is not None:
            res["quote"] = _price(req["pricing"], rows)
            if not res["quote"].get("ok"): return dict(res["quote"], contract=CONTRACT, contract_version=CONTRACT_VERSION, stage="pricing")
        v = verify(raw, rows, room, targets)
        res["validation"] = v
        if not v["passed"]: raise Abstain("validation_failed", "independent check failed: " + "; ".join(v["failures"]))
        return res
    except Abstain as e:
        return dict(cm._abstain(e), contract=CONTRACT, contract_version=CONTRACT_VERSION)


def _price(pr, rows):
    if not isinstance(pr, dict) or not isinstance(pr.get("lines"), dict): return {"ok": False, "reason": "invalid_request", "message": "pricing: {currency, lines: {layer_id: {unit_price, vat_pct}}}"}
    unknown = sorted(set(pr["lines"]) - {r["id"] for r in rows})
    if unknown: return {"ok": False, "reason": "unknown_layer_id", "message": "pricing.lines has ids that match no layer: %s" % ", ".join(map(str, unknown))[:200]}
    lines = []
    for r in rows:
        p = pr["lines"].get(r["id"])
        if p is None: continue
        if not isinstance(p, dict): return {"ok": False, "reason": "invalid_request", "message": "pricing.lines.%s must be an object" % r["id"]}
        lines.append({"id": r["id"], "quantity": str(r["packs"]), "unit": "u", "price_unit": "u", "unit_price": p.get("unit_price"), "vat_pct": p.get("vat_pct")})
    if not lines: return {"ok": False, "reason": "invalid_request", "message": "pricing given but no layer id matches"}
    return cm.quote({"currency": pr.get("currency"), "lines": lines})


def verify(raw, rows, room, targets):
    """Independent of the Fraction path, in Decimal (40 digits) from the PUBLISHED strings: re-select the deducted openings
    from room["openings"] with the same rule and recompute each target; recount quantity from the DECLARED rate (coverage
    inverted here); check the packaging bracket and the room's own validation."""
    fails = []
    if room is not None and not (room.get("validation") or {}).get("passed"): fails.append("room validation")
    with localcontext() as c:
        c.prec = 40
        q = {k: Decimal(v) for k, v in room["quantities"].items()} if room else {}
        for r in rows:
            t, d = targets[r["target"]], r["deduction"]
            if d is not None:                                               # deduction re-selected from published rule + openings
                if not mr.verify_deduct(d["rule"], t["_ded"]["openings"], d["deducted_m2"]): fails.append("layer %s deduction recount" % r["id"])
                exp = Decimal(t["_ded"]["gross"]) - Decimal(d["deducted_m2"])
            elif r["target"] in ROOM_TARGETS:
                exp = q[{"floor": "floor_area_m2", "ceiling": "ceiling_area_m2", "skirting": "skirting_m", "walls": "walls_gross_m2"}[r["target"]]]
            else:
                exp = Decimal(cm._out(t["quantity"]))
            if r["target"] == "walls" and d is None and room and room.get("openings"): fails.append("layer %s walls with openings but no deduction record" % r["id"])
            if abs(Decimal(r["target_quantity"]) - exp) > Decimal("0.000001"): fails.append("layer %s target recount" % r["id"])
            dr = r["declared_rate"]
            fr = F(dr["value"])
            rate = Decimal(fr.numerator) / Decimal(fr.denominator)
            if dr["form"] == "sheet_coverage":                              # coverage re-derived from the published sheet dimensions
                sd = {x: Decimal(v) for x, v in dr["sheet"].items()}
                cov = (sd["width"] - sd["side_lap"]) * (sd["length"] - sd["end_lap"])
                if abs(cov - rate) > Decimal("0.000001"): fails.append("layer %s sheet coverage" % r["id"])
            if dr["form"] in ("coverage", "sheet_coverage"): rate = 1 / rate
            base = Decimal(r["target_quantity"]) * rate * r["coats"] * (Decimal(r["thickness_mm"]) if r["thickness_mm"] else 1)
            ww = base * (100 + Decimal(r["waste_pct"])) / 100
            if abs(ww - Decimal(r["with_waste"])) > Decimal("0.000001"): fails.append("layer %s quantity recount" % r["id"])
            size = Decimal(r["pack_size"])
            packs = r["packs"]
            if not ((packs - 1) * size < ww <= packs * size or (ww == 0 and packs == 0)): fails.append("layer %s packaging bracket" % r["id"])
            if Decimal(r["target_quantity"]) < 0: fails.append("layer %s negative target" % r["id"])
    return {"passed": not fails, "failures": fails, "deduction_recount": True, "decimal_recount": True, "packaging_bracket": True}
