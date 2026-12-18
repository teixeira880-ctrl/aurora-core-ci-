"""Opening schedule quantities: windows and glazed screens (pane sizes from declared frame/mullion/transom sightlines,
glass area and mass from a declared surface mass), doors (leaves, frame and architrave lengths), perimeter joints.
EXPERIMENTAL, stdlib only, exact Fractions. No sightline, glass density, trim allowance or joint rule is built in.

items: [{"id", "kind": "window"|"door"|"screen", "width", "height", "count", "source",
         "glazing"?: {"columns", "rows", "frame_deduction": {"width", "height", "source"}, "mullion"?, "transom"?,
                      "glass"?: {"thickness_mm", "mass_per_m2_per_mm": {value, source}}},
         "frame"?: {"sides": 3|4}, "architrave"?: {"faces": 1|2, "allowance_per_piece"?: {value, unit, source}},
         "perimeter_joint"?: {"faces": 1|2}}]
  pane w = (W - frame_dw - (columns-1) mullion) / columns;  pane h = (H - frame_dh - (rows-1) transom) / rows
  glass area = pane w x pane h x columns x rows;  glass mass = area x thickness x declared kg/m2/mm
  frame length = 2H + W (3 sides, doors) | 2H + 2W (4 sides);  architrave = frame length x faces (+ 3 or 4 allowances x faces)
  perimeter joint (sealant) = 2(W + H) x faces
"""
from fractions import Fraction as F

import construction_math as cm
import engine_kit as k
import evidence

CONTRACT = "construction.openings.schedule"
CONTRACT_VERSION = "0.1.0"
STATUS = "EXPERIMENTAL"
Abstain = k.Abstain
KINDS = ("window", "door", "screen")
LIMITATIONS = ["rectangular openings and regular pane grids only (arched, raked or mixed-size panes not modelled)",
               "frame deductions, mullion/transom sightlines and glass surface mass come from the manufacturer, as declared",
               "no thermal, acoustic, structural (wind load) or safety-glass check is made"]


def _item(it, i):
    f = "items[%d]" % i
    if not isinstance(it, dict): raise Abstain("invalid_request", f + " must be an object", f)
    if it.get("kind") not in KINDS: raise Abstain("unknown_kind", f + ".kind: " + " | ".join(KINDS), f)
    W = k.length(it.get("width"), f + ".width", F(1, 10), F(50)); H = k.length(it.get("height"), f + ".height", F(1, 10), F(20))
    n = cm._count(it.get("count"), f + ".count")
    cls = [evidence.value_class(it.get("source"))]
    row = {"id": k.ident(it.get("id"), "item", i), "kind": it["kind"], "width_m": k.out(W), "height_m": k.out(H), "count": n,
           "opening_area_m2": k.out(W * H * n)}
    g = it.get("glazing")
    if g is not None:
        gf = f + ".glazing"
        cols, rows_ = cm._count(g.get("columns"), gf + ".columns"), cm._count(g.get("rows"), gf + ".rows")
        fd = g.get("frame_deduction")
        if not isinstance(fd, dict): raise Abstain("missing_frame_deduction", gf + ".frame_deduction {width, height, source} from the frame system (no default)", gf)
        dw, dh = k.length(fd.get("width"), gf + ".frame_deduction.width", F(0), W), k.length(fd.get("height"), gf + ".frame_deduction.height", F(0), H)
        cls.append(evidence.value_class(fd.get("source")))
        mu = k.length(g.get("mullion"), gf + ".mullion", F(0), W) if cols > 1 else F(0)
        tr = k.length(g.get("transom"), gf + ".transom", F(0), H) if rows_ > 1 else F(0)
        pw, ph = (W - dw - (cols - 1) * mu) / cols, (H - dh - (rows_ - 1) * tr) / rows_
        if pw <= 0 or ph <= 0: raise Abstain("invalid_geometry", gf + ": deductions leave no glass", gf)
        area = pw * ph * cols * rows_
        gl = {"panes": cols * rows_ * n, "pane_m": [k.out(pw), k.out(ph)], "area_each_m2": k.out(area), "area_m2": k.out(area * n), "_a": area * n}
        if g.get("glass") is not None:
            gg = g["glass"]
            t = k.number(gg.get("thickness_mm"), gf + ".glass.thickness_mm", F(2), F(100))
            m, c = k.declared(gg.get("mass_per_m2_per_mm"), gf + ".glass.mass_per_m2_per_mm", F(1, 10), F(10)); cls.append(c)
            gl["mass_kg"] = k.out(area * n * t * m)
        row["glazing"] = gl
    fr = it.get("frame")
    if fr is not None:
        s = fr.get("sides")
        if s not in (3, 4): raise Abstain("invalid_request", f + ".frame.sides: 3 (door, no sill) | 4", f)
        fl = 2 * H + (W if s == 3 else 2 * W)
        row["frame"] = {"sides": s, "length_each_m": k.out(fl), "length_m": k.out(fl * n)}
        ar = it.get("architrave")
        if ar is not None:
            fc = ar.get("faces")
            if fc not in (1, 2): raise Abstain("invalid_request", f + ".architrave.faces: 1 | 2", f)
            al = F(0)
            if ar.get("allowance_per_piece") is not None:
                a_, c = k.declared(ar["allowance_per_piece"], f + ".architrave.allowance_per_piece", F(0), F(1), is_length=True); cls.append(c)
                al = a_ * s
            row["architrave"] = {"faces": fc, "length_m": k.out((fl + al) * fc * n)}
    elif it.get("architrave") is not None:
        raise Abstain("invalid_request", f + ": architrave needs frame.sides", f)
    pj = it.get("perimeter_joint")
    if pj is not None:
        fc = pj.get("faces")
        if fc not in (1, 2): raise Abstain("invalid_request", f + ".perimeter_joint.faces: 1 | 2", f)
        row["perimeter_joint_m"] = k.out(2 * (W + H) * fc * n)
    row["evidence"] = evidence.weakest(cls)
    row["_x"] = (W, H, n, it)
    return row


def compute(req):
    try:
        if not isinstance(req, dict): raise Abstain("invalid_request", "the request must be a JSON object")
        items = req.get("items")
        if not isinstance(items, list) or not 1 <= len(items) <= 500: raise Abstain("missing_items", "items: 1..500", "items")
        rows = [_item(it, i) for i, it in enumerate(items)]
        if len({r["id"] for r in rows}) != len(rows): raise Abstain("duplicate_item_id", "item ids must be unique", "items")
        tg = sum((r["glazing"]["_a"] for r in rows if "glazing" in r), F(0))
        tot = {"glass_area_m2": k.out(tg), "frame_m": k.out(sum((F(r["frame"]["length_m"]) for r in rows if "frame" in r), F(0))),
               "architrave_m": k.out(sum((F(r["architrave"]["length_m"]) for r in rows if "architrave" in r), F(0))),
               "perimeter_joint_m": k.out(sum((F(r["perimeter_joint_m"]) for r in rows if "perimeter_joint_m" in r), F(0)))}
        res = {"ok": True, "contract": CONTRACT, "contract_version": CONTRACT_VERSION, "status": STATUS, "totals": tot,
               "evidence_basis": evidence.weakest([r["evidence"] for r in rows]), "limitations": LIMITATIONS}
        res["validation"] = verify(rows, tot)
        for r in rows:
            r.pop("_x"); r.get("glazing", {}).pop("_a", None)
        res["items"] = rows
        if not res["validation"]["passed"]: raise Abstain("validation_failed", "independent check failed: " + "; ".join(res["validation"]["failures"]))
        return res
    except Abstain as e:
        return dict(cm._abstain(e), contract=CONTRACT, contract_version=CONTRACT_VERSION)


def verify(rows, tot):
    """Glass area re-derived as opening area minus frame band minus mullion and transom strips (inclusion-exclusion at
    the crossings): W H - [W H - (W-dw)(H-dh)] - (c-1) mu (H-dh) - (r-1) tr (W-dw) + (c-1)(r-1) mu tr."""
    fails, tg = [], F(0)
    for r in rows:
        W, H, n, it = r["_x"]
        g = it.get("glazing")
        if g is not None:
            dw, dh = F(cm._length(g["frame_deduction"]["width"], "")[0]), F(cm._length(g["frame_deduction"]["height"], "")[0])
            c_, r_ = int(g["columns"]), int(g["rows"])
            mu = F(cm._length(g["mullion"], "")[0]) if c_ > 1 else F(0); tr = F(cm._length(g["transom"], "")[0]) if r_ > 1 else F(0)
            a = (W - dw) * (H - dh) - (c_ - 1) * mu * (H - dh) - (r_ - 1) * tr * (W - dw) + (c_ - 1) * (r_ - 1) * mu * tr
            if a * n != r["glazing"]["_a"]: fails.append("item %s glass area" % r["id"])
            tg += a * n
    if k.out(tg) != tot["glass_area_m2"]: fails.append("glass total")
    return {"passed": not fails, "failures": fails, "method": "strip subtraction with inclusion-exclusion"}
