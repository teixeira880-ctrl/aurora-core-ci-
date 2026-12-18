"""Masonry units and joint mortar (bricks, blocks): EXPERIMENTAL, stdlib only, exact Fractions. No built-in unit sizes,
blocks per m2, joint thicknesses, mortar consumption, densities or waste.

Input
  wall      a declared area surface (consumption.declared_surface): {id, kind: "area", gross_m2, openings?, deduction_rule?, source}
  units     EITHER geometric {"length", "height", "thickness" (lengths), "joint": {"bed", "head"} (lengths, "0" allowed for
            dry/thin-bed only if declared), "solid": true|false, "source"}
            OR declared {"per_m2": {"value", "source"}} (manufacturer figure)
  waste_pct explicit percentage on units ("0" allowed)
  mortar    optional: {"method": "geometric_solid", "waste_pct"} - joint volume for SOLID units only
            (hollow units, or units given per m2: declare the mortar as a consumption layer instead - abstain here)
  pack      optional {"size": units per pallet/pack}
Formulas
  per_m2   = 1 / ((length + head) x (height + bed))                      (geometric)
  units    = ceil(net_m2 x per_m2 x (1 + waste/100))
  mortar   = net_m2 x thickness x (1 - length x height x per_m2)  [m3]   (joint volume, solid units; then x (1 + waste/100))
"""
from decimal import Decimal, localcontext
from fractions import Fraction as F

import construction_math as cm
import consumption
import evidence
import measurement_rules as mr

CONTRACT = "construction.masonry.units"
CONTRACT_VERSION = "0.1.0"
STATUS = "EXPERIMENTAL"
Abstain = cm.Abstain
LIMITATIONS = ["courses, bonds, cut units at ends/corners and lintels are not modelled: per_m2 is the running-bond average",
               "geometric mortar = joint volume of SOLID units only; frogs, perforations and hollow cores are not modelled",
               "no unit size, joint thickness, mortar consumption or waste is assumed"]


def _len(q, f, lo=F(0), hi=F(10)):
    x = F(cm._length(q, f)[0])
    if not lo <= x <= hi: raise Abstain("out_of_bounds", "%s outside [%s, %s] m" % (f, lo, hi), f)
    return x


def _pct(v, f):
    x = F(cm._number(v, f))
    if not 0 <= x <= 100: raise Abstain("out_of_bounds", f + " outside [0, 100] %", f)
    return x


def compute(req):
    try:
        if not isinstance(req, dict): raise Abstain("invalid_request", "the request must be a JSON object")
        wall = req.get("wall")
        if not isinstance(wall, dict) or wall.get("kind") != "area": raise Abstain("missing_wall", "wall: declared area surface {id, kind: area, gross_m2, openings?, source}", "wall")
        _, t = consumption.declared_surface(wall, req)
        net, wall_cls = t["quantity"], t["class"]
        u = req.get("units")
        if not isinstance(u, dict): raise Abstain("missing_units", "units: geometric {length, height, thickness, joint {bed, head}, solid} or declared {per_m2}", "units")
        if "waste_pct" not in req: raise Abstain("missing_waste", "waste_pct: explicit ('0' if none); never assumed", "waste_pct")
        waste = _pct(req["waste_pct"], "waste_pct")
        geo = None
        if "per_m2" in u:
            pm = u["per_m2"] if isinstance(u["per_m2"], dict) else {}
            per = F(cm._number(pm.get("value"), "units.per_m2.value"))
            if not F(0) < per <= 1000: raise Abstain("out_of_bounds", "units.per_m2 outside (0, 1000]", "units")
            per_cls, how = evidence.value_class(pm.get("source")), "declared"
        else:
            for k in ("length", "height", "thickness", "joint"):
                if k not in u: raise Abstain("missing_unit_dimension", "units.%s required (no default unit size or joint)" % k, "units")
            if not isinstance(u["joint"], dict) or "bed" not in u["joint"] or "head" not in u["joint"]:
                raise Abstain("missing_joint", "units.joint {bed, head}: joint thicknesses as specified ('0' only if declared)", "units")
            if not isinstance(u.get("solid"), bool): raise Abstain("missing_solid", "units.solid true|false (hollow units have no geometric mortar)", "units")
            L, H, T = _len(u["length"], "units.length", F(1, 100)), _len(u["height"], "units.height", F(1, 100)), _len(u["thickness"], "units.thickness", F(1, 100))
            jb, jh = _len(u["joint"]["bed"], "units.joint.bed", F(0), F(1, 10)), _len(u["joint"]["head"], "units.joint.head", F(0), F(1, 10))
            per = 1 / ((L + jh) * (H + jb))
            per_cls, how = evidence.value_class(u.get("source")), "geometric"
            geo = {"length": L, "height": H, "thickness": T, "bed": jb, "head": jh, "solid": u["solid"]}
        units_exact = net * per * (100 + waste) / 100
        units = int(-(-units_exact // 1))
        res = {"ok": True, "contract": CONTRACT, "contract_version": CONTRACT_VERSION, "status": STATUS,
               "wall": {"net_m2": cm._out(net), "evidence": wall_cls, "deduction": t["deduction"]},
               "per_m2": {"value": consumption._exact(per), "how": how, "evidence": per_cls},
               "units": {"exact": cm._out(units_exact), "count": units, "waste_pct": cm._out(waste),
                         "evidence": evidence.weakest([wall_cls, per_cls] + (["estimated"] if waste else []))},
               "limitations": LIMITATIONS}
        if geo: res["unit_geometry_m"] = {k: (cm._out(v) if isinstance(v, F) else v) for k, v in geo.items()}
        pk = req.get("pack")
        if pk is not None:
            size = F(cm._count((pk or {}).get("size"), "pack.size"))
            res["packs"] = {"size": int(size), "count": int(-(-units // size))}
        mo = req.get("mortar")
        if mo is not None:
            if not isinstance(mo, dict) or mo.get("method") != "geometric_solid":
                raise Abstain("invalid_request", "mortar.method: geometric_solid (otherwise declare the mortar as a consumption layer)", "mortar")
            if geo is None: raise Abstain("mortar_not_derivable", "units given per m2: joint geometry unknown; declare the mortar consumption instead", "mortar")
            if not geo["solid"]: raise Abstain("mortar_not_derivable", "hollow units: geometric joint volume would be wrong; declare the manufacturer's mortar consumption", "mortar")
            if "waste_pct" not in mo: raise Abstain("missing_waste", "mortar.waste_pct: explicit", "mortar")
            mw = _pct(mo["waste_pct"], "mortar.waste_pct")
            vol = net * geo["thickness"] * (1 - geo["length"] * geo["height"] * per)
            res["mortar"] = {"joint_volume_m3": cm._out(vol), "with_waste_m3": cm._out(vol * (100 + mw) / 100), "waste_pct": cm._out(mw),
                             "evidence": evidence.weakest([wall_cls, per_cls] + (["estimated"] if mw else []))}
        v = verify(res, t)
        res["validation"] = v
        if not v["passed"]: raise Abstain("validation_failed", "independent check failed: " + "; ".join(v["failures"]))
        return res
    except Abstain as e:
        return dict(cm._abstain(e), contract=CONTRACT, contract_version=CONTRACT_VERSION)


def verify(res, t):
    """Decimal recount from published values; different formulation for mortar: wall volume minus the volume of the
    units that fit in it (net x thickness - count_exact x unit volume)."""
    fails = []
    with localcontext() as c:
        c.prec = 40
        if res["wall"]["deduction"] is not None and not mr.verify_deduct(res["wall"]["deduction"]["rule"], t["_ded"]["openings"], res["wall"]["deduction"]["deducted_m2"]):
            fails.append("deduction recount")
        fr = F(res["per_m2"]["value"]); per = Decimal(fr.numerator) / Decimal(fr.denominator)
        net = Decimal(res["wall"]["net_m2"])
        g = res.get("unit_geometry_m")
        if g:
            alt = 1 / ((Decimal(g["length"]) + Decimal(g["head"])) * (Decimal(g["height"]) + Decimal(g["bed"])))
            if abs(alt - per) > Decimal("1e-12"): fails.append("per_m2 recount")
        ex = net * per * (100 + Decimal(res["units"]["waste_pct"])) / 100
        if abs(ex - Decimal(res["units"]["exact"])) > Decimal("0.000001"): fails.append("units recount")
        n = res["units"]["count"]
        if not (n - 1 < ex <= n or (ex == 0 and n == 0)): fails.append("units rounding bracket")
        if "mortar" in res:
            ucount = net * per
            vol = net * Decimal(g["thickness"]) - ucount * Decimal(g["length"]) * Decimal(g["height"]) * Decimal(g["thickness"])
            if abs(vol - Decimal(res["mortar"]["joint_volume_m3"])) > Decimal("0.000001"): fails.append("mortar recount")
            if vol < 0: fails.append("negative mortar")
    return {"passed": not fails, "failures": fails, "decimal_recount": True, "alternative_mortar_formulation": "mortar" in res}
