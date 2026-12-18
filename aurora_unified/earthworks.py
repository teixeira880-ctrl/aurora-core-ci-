"""Earthworks volumes: excavation (pits, trenches, cross-sections) and fill, in BANK (in situ) volume, with LOOSE and
fill-requirement volumes ONLY when the project declares the factors. EXPERIMENTAL, stdlib only, exact Fractions.
No slope, working space, swell or compaction factor is built in.

items: [{"id", "kind": "pit"|"trench"|"sections", "use": "excavation"|"fill", "source", ...}]
  pit     {length, width, depth, working_space, sides: {"vertical": true} | {"slope_h_per_v": {value, source}}}
          bottom a = length + 2 ws, b = width + 2 ws; slope s (horizontal per vertical) on all four sides
          V = d/6 (A_bottom + 4 A_mid + A_top)          (prismoidal formula; exact for this solid)
  trench  {length, width, depth, working_space, sides}: slope on the two long sides only, vertical ends
          V = L d (b + s d),  b = width + 2 ws
  sections {"method": "average_end_area"|"prismoidal", "sections": [{chainage, area_m2}]}
          average end area: sum (A_i + A_i+1)/2 x (c_i+1 - c_i)
          prismoidal (Simpson): equally spaced, odd number of sections; V = h/3 (A0 + 4 A1 + 2 A2 + ... + An)
factors (each optional, each {value, source}; outputs that need a missing factor are listed in not_computed):
  swell_pct            loose = bank x (1 + swell/100)                 (transport of excavated material)
  bank_per_compacted   fill bank volume needed = compacted fill x ratio
  reuse_fraction       part of the excavated bank volume reused as fill (0..1)
"""
from fractions import Fraction as F
from decimal import Decimal, localcontext

import construction_math as cm
import engine_kit as k
import evidence

CONTRACT = "construction.earthworks.volumes"
CONTRACT_VERSION = "0.1.0"
STATUS = "EXPERIMENTAL"
Abstain = k.Abstain
MAX_ITEMS = 200
LIMITATIONS = ["regular pits and trenches with plane sides, or volumes between declared cross-sections (no terrain model)",
               "cross-section areas are inputs: the engine does not derive them from a ground survey",
               "no slope, working space, swell, compaction or reuse factor is assumed; stability of slopes is NOT checked",
               "volumes only: no structural, geotechnical or safety assessment"]


def _sides(sd, f):
    if not isinstance(sd, dict): raise Abstain("missing_sides", f + ": {vertical: true} or {slope_h_per_v: {value, source}} (no default slope)", f)
    if sd.get("vertical") is True: return F(0), None
    if "slope_h_per_v" in sd: return k.declared(sd["slope_h_per_v"], f + ".slope_h_per_v", F(0), F(10))
    raise Abstain("missing_sides", f + ": {vertical: true} or {slope_h_per_v: {value, source}}", f)


def _item(it, i):
    f = "items[%d]" % i
    if not isinstance(it, dict): raise Abstain("invalid_request", f + " must be an object", f)
    kind, use = it.get("kind"), it.get("use")
    if use not in ("excavation", "fill"): raise Abstain("missing_use", f + ".use: excavation | fill", f)
    cls = [evidence.value_class(it.get("source"))]
    row = {"id": k.ident(it.get("id"), "item", i), "kind": kind, "use": use}
    if kind in ("pit", "trench"):
        L = k.length(it.get("length"), f + ".length", F(1, 100), F(10 ** 4))
        W = k.length(it.get("width"), f + ".width", F(1, 100), F(1000))
        d = k.length(it.get("depth"), f + ".depth", F(1, 100), F(100))
        ws = k.length(it.get("working_space"), f + ".working_space", F(0), F(10))
        s, sc = _sides(it.get("sides"), f + ".sides")
        if sc: cls.append(sc)
        a, b = L + 2 * ws, W + 2 * ws
        if kind == "pit":
            A0, Am, A1 = a * b, (a + s * d) * (b + s * d), (a + 2 * s * d) * (b + 2 * s * d)
            V = d / 6 * (A0 + 4 * Am + A1)
            top = (a + 2 * s * d, b + 2 * s * d)
        else:
            V = a * d * (b + s * d)                     # slopes on the long sides only; length a includes working space at the ends
            top = (a, b + 2 * s * d)
        row.update({"bottom_m": [k.out(a), k.out(b)], "top_m": [k.out(top[0]), k.out(top[1])], "depth_m": k.out(d),
                    "slope_h_per_v": k.out(s), "working_space_m": k.out(ws), "_g": (kind, a, b, d, s)})
    elif kind == "sections":
        m = it.get("method")
        if m not in ("average_end_area", "prismoidal"): raise Abstain("missing_method", f + ".method: average_end_area | prismoidal (no default)", f)
        secs = it.get("sections")
        if not isinstance(secs, list) or len(secs) < 2 or len(secs) > 2000: raise Abstain("invalid_sections", f + ".sections: 2..2000", f)
        pts = [(k.number(s_.get("chainage"), "%s.sections[%d].chainage" % (f, j), F(0), F(10 ** 6)),
                k.number(s_.get("area_m2"), "%s.sections[%d].area_m2" % (f, j), F(0), F(10 ** 5))) for j, s_ in enumerate(secs)]
        if any(pts[j + 1][0] <= pts[j][0] for j in range(len(pts) - 1)): raise Abstain("invalid_sections", f + ": chainages must increase", f)
        if m == "average_end_area":
            V = sum((pts[j][1] + pts[j + 1][1]) / 2 * (pts[j + 1][0] - pts[j][0]) for j in range(len(pts) - 1))
        else:
            h = pts[1][0] - pts[0][0]
            if len(pts) % 2 == 0 or any(pts[j + 1][0] - pts[j][0] != h for j in range(len(pts) - 1)):
                raise Abstain("prismoidal_needs_odd_equal_spacing", f + ": prismoidal needs an odd number of equally spaced sections", f)
            A = [p[1] for p in pts]
            V = h / 3 * (A[0] + A[-1] + 4 * sum(A[1:-1:2]) + 2 * sum(A[2:-1:2]))
        row.update({"method": m, "sections": len(pts), "_g": ("sections", m, pts)})
    else:
        raise Abstain("unknown_kind", f + ".kind: pit | trench | sections", f)
    row["volume_m3"] = V
    row["evidence"] = evidence.weakest(cls)
    return row


def compute(req):
    try:
        if not isinstance(req, dict): raise Abstain("invalid_request", "the request must be a JSON object")
        items = req.get("items")
        if not isinstance(items, list) or not 1 <= len(items) <= MAX_ITEMS: raise Abstain("missing_items", "items: 1..%d" % MAX_ITEMS, "items")
        rows = [_item(it, i) for i, it in enumerate(items)]
        if len({r["id"] for r in rows}) != len(rows): raise Abstain("duplicate_item_id", "item ids must be unique", "items")
        exc = sum((r["volume_m3"] for r in rows if r["use"] == "excavation"), F(0))
        fill = sum((r["volume_m3"] for r in rows if r["use"] == "fill"), F(0))
        fac, not_computed, cls = req.get("factors") or {}, [], [r["evidence"] for r in rows]
        totals = {"excavation_bank_m3": k.out(exc), "fill_compacted_m3": k.out(fill)}
        if "swell_pct" in fac:
            sw, c = k.declared(fac["swell_pct"], "factors.swell_pct", F(0), F(200)); cls.append(c)
            totals["excavation_loose_m3"] = k.out(exc * (100 + sw) / 100)
        elif exc: not_computed.append("excavation_loose_m3: factors.swell_pct not declared")
        need = None
        if "bank_per_compacted" in fac:
            bp, c = k.declared(fac["bank_per_compacted"], "factors.bank_per_compacted", F(1, 2), F(3)); cls.append(c)
            need = fill * bp
            totals["fill_bank_needed_m3"] = k.out(need)
        elif fill: not_computed.append("fill_bank_needed_m3: factors.bank_per_compacted not declared")
        if "reuse_fraction" in fac:
            ru, c = k.declared(fac["reuse_fraction"], "factors.reuse_fraction", F(0), F(1)); cls.append(c)
            if need is None: not_computed.append("balance: needs bank_per_compacted")
            else:
                reused = min(exc * ru, need)
                totals.update({"reused_bank_m3": k.out(reused), "import_bank_m3": k.out(need - reused), "surplus_bank_m3": k.out(exc - reused)})
        for r in rows: r["volume_m3"] = k.out(r["volume_m3"])
        res = {"ok": True, "contract": CONTRACT, "contract_version": CONTRACT_VERSION, "status": STATUS,
               "items": [{x: v for x, v in r.items() if x != "_g"} for r in rows], "totals": totals, "not_computed": not_computed,
               "evidence_basis": evidence.weakest(cls), "limitations": LIMITATIONS}
        res["validation"] = verify(res, rows)
        if not res["validation"]["passed"]: raise Abstain("validation_failed", "independent check failed: " + "; ".join(res["validation"]["failures"]))
        return res
    except Abstain as e:
        return dict(cm._abstain(e), contract=CONTRACT, contract_version=CONTRACT_VERSION)


def verify(res, rows):
    """Different formulation: pits by decomposition (central prism + 4 side wedges + 4 corner pyramids), trenches by
    prism + 2 wedges, sections by trapezoids re-summed in Decimal (average end) or pairwise prismoidal; totals re-added."""
    fails = []
    with localcontext() as c:
        c.prec = 50
        tot = {"excavation": Decimal(0), "fill": Decimal(0)}
        for r in rows:
            g, V = r["_g"], Decimal(r["volume_m3"])
            if g[0] == "pit":
                _, a, b, d, s = (Decimal(x.numerator) / Decimal(x.denominator) if isinstance(x, F) else x for x in g)
                chk = a * b * d + (a + b) * s * d * d + Decimal(4) / 3 * s * s * d * d * d
            elif g[0] == "trench":
                _, a, b, d, s = (Decimal(x.numerator) / Decimal(x.denominator) if isinstance(x, F) else x for x in g)
                chk = a * b * d + 2 * a * (s * d * d / 2)
            else:
                pts = [(Decimal(p.numerator) / p.denominator, Decimal(a_.numerator) / a_.denominator) for p, a_ in g[2]]
                if g[1] == "average_end_area": chk = sum((pts[j + 1][0] - pts[j][0]) * (pts[j][1] + pts[j + 1][1]) / 2 for j in range(len(pts) - 1))
                else: chk = sum((pts[j + 2][0] - pts[j][0]) / 6 * (pts[j][1] + 4 * pts[j + 1][1] + pts[j + 2][1]) for j in range(0, len(pts) - 2, 2))
            if abs(chk - V) > Decimal("1e-6"): fails.append("item %s volume %s != %s" % (r["id"], V, chk))
            tot[r["use"]] += V
        if abs(tot["excavation"] - Decimal(res["totals"]["excavation_bank_m3"])) > Decimal("1e-5"): fails.append("excavation total")
        if abs(tot["fill"] - Decimal(res["totals"]["fill_compacted_m3"])) > Decimal("1e-5"): fails.append("fill total")
    return {"passed": not fails, "failures": fails, "method": "decomposition / re-summation"}
