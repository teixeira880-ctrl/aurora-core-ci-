"""Reinforcement QUANTITIES from a SPECIFIED bar schedule (the design is given; nothing is designed or checked here).
EXPERIMENTAL, stdlib only. No bend deduction, hook, lap, steel density or mass per metre is built in.

bars: [{"mark", "diameter": {value, unit}, "count" (per member), "members", "source",
        "cut_length": {value, unit, source}                         -- as scheduled, OR
        "segments": [lengths] + "bend_deduction": {per_bend: {value, unit, source}} | "none_declared"
                    (bends = len(segments) - 1; "none_declared" = the schedule says the segment sum is the cut length),
        "laps"?: {"count", "length": {value, unit, source}}}]       -- laps per bar, declared
mass: {"per_m": {"<diameter mm>": {value, source}}}  (kg/m per diameter)  OR  {"steel_density": {value, source}} (kg/m3,
      mass/m = rho x pi d^2 / 4, pi to 60 digits, published to 1e-6 and flagged rounded)
stock?: {"length": {value, unit}} -> pieces per stock bar = floor(stock / cut), bars per mark (no nesting across marks)
waste_pct: explicit.
"""
from decimal import Decimal, ROUND_HALF_UP, localcontext
from fractions import Fraction as F

import construction_math as cm
import engine_kit as k
import evidence

CONTRACT = "construction.rebar.schedule"
CONTRACT_VERSION = "0.1.0"
STATUS = "EXPERIMENTAL"
Abstain = k.Abstain
Q6 = Decimal("1e-6")
LIMITATIONS = ["quantifies a schedule that a qualified designer has specified: no design, anchorage, cover or code check",
               "bend deductions, hooks and laps are taken as declared; none is derived from a standard",
               "stock cutting: identical pieces per stock bar within one mark; bars longer than stock need declared laps"]


def _dkey(d_m): return k.out(d_m * 1000).rstrip("0").rstrip(".")


def _bar(b, i):
    f = "bars[%d]" % i
    if not isinstance(b, dict): raise Abstain("invalid_request", f + " must be an object", f)
    d = k.length(b.get("diameter"), f + ".diameter", F(4, 1000), F(60, 1000))
    n, m = cm._count(b.get("count"), f + ".count"), cm._count(b.get("members"), f + ".members")
    cls = [evidence.value_class(b.get("source"))]
    if b.get("cut_length") is not None:
        if b.get("segments") is not None: raise Abstain("invalid_request", f + ": give cut_length OR segments, not both", f)
        cut, c = k.declared(b["cut_length"], f + ".cut_length", F(1, 100), F(30), is_length=True); cls.append(c); how = "scheduled"
    else:
        seg = b.get("segments")
        if not isinstance(seg, list) or not 1 <= len(seg) <= 20: raise Abstain("missing_cut_length", f + ": cut_length or segments (1..20)", f)
        segs = [k.length(s, "%s.segments[%d]" % (f, j), F(1, 1000), F(30)) for j, s in enumerate(seg)]
        bends = len(segs) - 1
        bd = b.get("bend_deduction")
        if bd == "none_declared": per = F(0); how = "segments, no bend deduction (declared)"
        elif isinstance(bd, dict) and "per_bend" in bd:
            per, c = k.declared(bd["per_bend"], f + ".bend_deduction.per_bend", F(0), F(1, 2), is_length=True); cls.append(c); how = "segments - bends x declared deduction"
        elif bends == 0: per = F(0); how = "straight bar"
        else: raise Abstain("missing_bend_deduction", f + ".bend_deduction: {per_bend: {value, unit, source}} or 'none_declared' (not derived from any standard)", f)
        cut = sum(segs) - bends * per
        if cut <= 0: raise Abstain("out_of_bounds", f + ": cut length <= 0", f)
    lap = F(0)
    if b.get("laps") is not None:
        lp = b["laps"]
        if not isinstance(lp, dict): raise Abstain("invalid_request", f + ".laps: {count, length}", f)
        ln, c = k.declared(lp.get("length"), f + ".laps.length", F(1, 100), F(10), is_length=True); cls.append(c)
        lap = cm._count(lp.get("count"), f + ".laps.count") * ln
    each = cut + lap
    return {"mark": k.ident(b.get("mark"), "mark", i), "diameter_mm": _dkey(d), "bars": n * m, "cut_length_m": k.out(cut), "cut_length_how": how,
            "laps_m": k.out(lap), "length_each_m": k.out(each), "total_m": k.out(each * n * m), "evidence": evidence.weakest(cls),
            "_x": (d, cut, each, n * m)}


def compute(req):
    try:
        if not isinstance(req, dict): raise Abstain("invalid_request", "the request must be a JSON object")
        bars = req.get("bars")
        if not isinstance(bars, list) or not 1 <= len(bars) <= 1000: raise Abstain("missing_bars", "bars: 1..1000", "bars")
        w = k.waste(req)
        rows = [_bar(b, i) for i, b in enumerate(bars)]
        if len({r["mark"] for r in rows}) != len(rows): raise Abstain("duplicate_mark", "bar marks must be unique", "bars")
        mass = req.get("mass")
        if not isinstance(mass, dict) or not (("per_m" in mass) ^ ("steel_density" in mass)):
            raise Abstain("missing_mass_basis", "mass: {per_m: {<diameter mm>: {value, source}}} OR {steel_density: {value, source}} (no default density)", "mass")
        cls, rounded, per_m = [r["evidence"] for r in rows], False, {}
        if "per_m" in mass:
            pm = mass["per_m"]
            for r in rows:
                dk = r["diameter_mm"]
                if not isinstance(pm, dict) or dk not in pm: raise Abstain("missing_mass_per_m", "mass.per_m.%s (kg/m) not declared" % dk, "mass.per_m")
                if dk not in per_m:
                    v, c = k.declared(pm[dk], "mass.per_m." + dk, F(1, 100), F(30)); per_m[dk] = v; cls.append(c)
            how = "declared kg/m per diameter"
        else:
            rho, c = k.declared(mass["steel_density"], "mass.steel_density", F(1000), F(20000)); cls.append(c)
            with localcontext() as cx:
                cx.prec = 60
                p = k.pi()
                for r in rows:
                    d = r["_x"][0]
                    v = Decimal(rho.numerator) / rho.denominator * p * (Decimal(d.numerator) / d.denominator) ** 2 / 4
                    per_m[r["diameter_mm"]] = F(v.quantize(Decimal("1e-9"), rounding=ROUND_HALF_UP))
            rounded, how = True, "density x pi d^2/4 (pi to 60 digits; kg/m rounded to 1e-9)"
        kf = (100 + w) / 100
        by = {}
        for r in rows:
            r["mass_per_m"] = k.out(per_m[r["diameter_mm"]])
            r["mass_kg"] = k.out(F(r["total_m"]) * per_m[r["diameter_mm"]])
            t = by.setdefault(r["diameter_mm"], {"length_m": F(0), "mass_kg": F(0)})
            t["length_m"] += F(r["total_m"]); t["mass_kg"] += F(r["total_m"]) * per_m[r["diameter_mm"]]
        stock = req.get("stock")
        if stock is not None:
            st = k.length((stock or {}).get("length"), "stock.length", F(1), F(30))
            for r in rows:
                each = r["_x"][2]
                if each > st: raise Abstain("bar_longer_than_stock", "mark %s: %s m > stock %s m: declare laps or a longer stock" % (r["mark"], r["length_each_m"], k.out(st)), "stock")
                ppb = int(st // each); r["pieces_per_stock"] = ppb; r["stock_bars"] = k.ceil(r["_x"][3] * kf / ppb)
        total = sum(t["mass_kg"] for t in by.values())
        res = {"ok": True, "contract": CONTRACT, "contract_version": CONTRACT_VERSION, "status": STATUS, "waste_pct": k.out(w),
               "mass_basis": how, "mass_per_m_rounded": rounded,
               "marks": [{x: v for x, v in r.items() if x != "_x"} for r in rows],
               "by_diameter": {d: {"length_m": k.out(t["length_m"]), "mass_kg": k.out(t["mass_kg"]), "with_waste_kg": k.out(t["mass_kg"] * kf)} for d, t in sorted(by.items(), key=lambda x: F(x[0]))},
               "total_mass_kg": k.out(total), "total_with_waste_kg": k.out(total * kf),
               "evidence_basis": evidence.weakest(cls + (["estimated"] if w else [])), "limitations": LIMITATIONS}
        res["validation"] = verify(res)
        if not res["validation"]["passed"]: raise Abstain("validation_failed", "independent check failed: " + "; ".join(res["validation"]["failures"]))
        return res
    except Abstain as e:
        return dict(cm._abstain(e), contract=CONTRACT, contract_version=CONTRACT_VERSION)


def verify(res):
    """Re-sum mass mark by mark in Decimal (a different grouping from the per-diameter totals) and check stock brackets."""
    fails = []
    with localcontext() as c:
        c.prec = 50
        tot = sum(Decimal(m["total_m"]) * Decimal(m["mass_per_m"]) for m in res["marks"])
        if abs(tot - Decimal(res["total_mass_kg"])) > Decimal("1e-4"): fails.append("total mass %s != %s" % (tot, res["total_mass_kg"]))
        for m in res["marks"]:
            if Decimal(m["total_m"]) != Decimal(m["length_each_m"]) * m["bars"]: fails.append("mark %s length" % m["mark"])
            if "stock_bars" in m:
                need = m["bars"] * (100 + Decimal(res["waste_pct"])) / 100
                if not (m["stock_bars"] - 1) * m["pieces_per_stock"] < need <= m["stock_bars"] * m["pieces_per_stock"]: fails.append("mark %s stock" % m["mark"])
    return {"passed": not fails, "failures": fails, "method": "per-mark re-summation in Decimal"}
