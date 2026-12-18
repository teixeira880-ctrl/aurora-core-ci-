"""Formwork contact area of rectangular concrete elements from their dimensions and the faces the project says are
formed. EXPERIMENTAL, stdlib only, exact Fractions. Concrete VOLUME is not computed here (calculations.concrete_volume
exists); structural design is not done anywhere in this engine.

elements: [{"id", "a", "b", "h", "count", "source",
            "formed": {"sides_along_a": 0|1|2, "sides_along_b": 0|1|2, "bottom": 0|1, "top": 0|1},
            "side_height_reduction"?: {value, unit, source}   e.g. slab cast with a beam: side faces shortened
            "openings"?: [{id, width, height, count}], "deduction_rule"?: (measurement_rules), "reveals"?: true|false}]
  a, b = plan dimensions, h = vertical dimension. Face areas: along a: a x (h - r), along b: b x (h - r), bottom/top: a x b.
  Openings (walls): deducted from BOTH faces along a by the declared rule; reveals (when true) add the opening perimeter x b.
No face is assumed formed: "formed" is required and every key in it must be given.
"""
from fractions import Fraction as F

import construction_math as cm
import engine_kit as k
import evidence
import measurement_rules as mr

CONTRACT = "construction.formwork.contact_area"
CONTRACT_VERSION = "0.1.0"
STATUS = "EXPERIMENTAL"
Abstain = k.Abstain
FACES = ("sides_along_a", "sides_along_b", "bottom", "top")
LIMITATIONS = ["rectangular elements only (circular columns, tapered or curved elements not modelled)",
               "which faces are formed, and any side-height reduction, are declared by the project",
               "contact area only: no formwork system design, ties, props, or concrete pressure check",
               "concrete volume is a separate capability (calculations.concrete_volume)"]


def _el(e, i):
    f = "elements[%d]" % i
    if not isinstance(e, dict): raise Abstain("invalid_request", f + " must be an object", f)
    a = k.length(e.get("a"), f + ".a", F(1, 100), F(1000)); b = k.length(e.get("b"), f + ".b", F(1, 100), F(1000))
    h = k.length(e.get("h"), f + ".h", F(1, 100), F(200))
    n = cm._count(e.get("count"), f + ".count")
    fm = e.get("formed")
    if not isinstance(fm, dict) or any(x not in fm for x in FACES):
        raise Abstain("missing_formed_faces", f + ".formed: declare %s (no face is assumed formed)" % ", ".join(FACES), f)
    lim = {"sides_along_a": 2, "sides_along_b": 2, "bottom": 1, "top": 1}
    cnt = {}
    for x in FACES:
        v = fm[x]
        if isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= lim[x]: raise Abstain("invalid_formed_faces", "%s.formed.%s: 0..%d" % (f, x, lim[x]), f)
        cnt[x] = v
    cls = [evidence.value_class(e.get("source"))]
    r = F(0)
    if e.get("side_height_reduction") is not None:
        r, c = k.declared(e["side_height_reduction"], f + ".side_height_reduction", F(0), h, is_length=True); cls.append(c)
        if r >= h: raise Abstain("out_of_bounds", f + ".side_height_reduction must be below h", f)
    hs = h - r
    faces = {"sides_along_a": a * hs * cnt["sides_along_a"], "sides_along_b": b * hs * cnt["sides_along_b"],
             "bottom": a * b * cnt["bottom"], "top": a * b * cnt["top"]}
    ded = F(0); rev = F(0); rule_pub = None
    ops = e.get("openings") or []
    if ops:
        if cnt["sides_along_a"] == 0: raise Abstain("invalid_request", f + ": openings need formed faces along a", f)
        res = mr.resolve(e.get("deduction_rule"), e.get("measurement_profiles"), f + ".deduction_rule")
        norm = []
        for j, o in enumerate(ops):
            g = "%s.openings[%d]" % (f, j)
            ow = k.length(o.get("width"), g + ".width", F(1, 100), a); oh = k.length(o.get("height"), g + ".height", F(1, 100), hs)
            norm.append({"id": str(o.get("id") or "o%d" % j), "width": ow, "height": oh, "count": cm._count(o.get("count"), g + ".count")})
        dd, _rows = mr.deduct(res["rule"], [{"id": o["id"], "unit_area_m2": o["width"] * o["height"], "count": o["count"]} for o in norm])
        ded = dd * cnt["sides_along_a"]
        if res["evidence_class"]: cls.append(res["evidence_class"])
        if not isinstance(e.get("reveals"), bool): raise Abstain("missing_reveals", f + ".reveals true|false: are opening reveals formed?", f)
        if e["reveals"]: rev = sum(2 * (o["width"] + o["height"]) * o["count"] for o in norm) * b
        rule_pub = mr.published(res["rule"])
    each = sum(faces.values()) - ded + rev
    return {"id": k.ident(e.get("id"), "element", i), "count": n, "dims_m": [k.out(a), k.out(b), k.out(h)], "side_height_m": k.out(hs),
            "formed": cnt, "faces_m2": {x: k.out(v) for x, v in faces.items()}, "openings_deducted_m2": k.out(ded), "reveals_m2": k.out(rev),
            "deduction_rule": rule_pub, "area_each_m2": k.out(each), "area_m2": k.out(each * n), "evidence": evidence.weakest(cls),
            "_x": (a, b, hs, cnt, ded, rev, n)}


def compute(req):
    try:
        if not isinstance(req, dict): raise Abstain("invalid_request", "the request must be a JSON object")
        els = req.get("elements")
        if not isinstance(els, list) or not 1 <= len(els) <= 500: raise Abstain("missing_elements", "elements: 1..500", "elements")
        rows = [_el(e, i) for i, e in enumerate(els)]
        if len({r["id"] for r in rows}) != len(rows): raise Abstain("duplicate_element_id", "element ids must be unique", "elements")
        tot = sum(F(r["area_m2"]) for r in rows)
        res = {"ok": True, "contract": CONTRACT, "contract_version": CONTRACT_VERSION, "status": STATUS,
               "elements": [{x: v for x, v in r.items() if x != "_x"} for r in rows], "total_contact_m2": k.out(tot),
               "evidence_basis": evidence.weakest([r["evidence"] for r in rows]), "limitations": LIMITATIONS}
        res["validation"] = verify(res, rows)
        if not res["validation"]["passed"]: raise Abstain("validation_failed", "independent check failed: " + "; ".join(res["validation"]["failures"]))
        return res
    except Abstain as e:
        return dict(cm._abstain(e), contract=CONTRACT, contract_version=CONTRACT_VERSION)


def verify(res, rows):
    """Different formulation: full surface of the box 2(ab + ah' + bh') minus the faces NOT formed, then openings."""
    fails = []
    for r in rows:
        a, b, hs, cnt, ded, rev, n = r["_x"]
        full = 2 * (a * b + a * hs + b * hs)
        unformed = (2 - cnt["sides_along_a"]) * a * hs + (2 - cnt["sides_along_b"]) * b * hs + (1 - cnt["bottom"]) * a * b + (1 - cnt["top"]) * a * b
        chk = (full - unformed - ded + rev) * n
        if k.out(chk) != r["area_m2"]: fails.append("element %s: %s != %s" % (r["id"], k.out(chk), r["area_m2"]))
    if k.out(sum(F(r["area_m2"]) for r in rows)) != res["total_contact_m2"]: fails.append("total")
    return {"passed": not fails, "failures": fails, "method": "box surface minus unformed faces"}
