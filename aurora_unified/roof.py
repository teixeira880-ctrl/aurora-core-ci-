"""Roof planes: true (sloped) area from a projected area and a DECLARED slope. EXPERIMENTAL, stdlib only.
No default slope, no clamping (ConstruPilot's calculators.py:390-397 treats a missing pitch as 0 and clamps at 75 deg;
here a missing slope abstains and a slope outside the bounds is refused).

Input: {"planes": [{"id", "projected_m2", "slope": {"value", "unit": "%" | "deg"}, "run"? (length), "source"}]}
  %   : p = value/100;      true = projected x sqrt(1 + p^2)        rise = run x p          slope length = run x sqrt(1+p^2)
  deg : true = projected / cos(theta)                               rise = run x tan(theta)  slope length = run / cos(theta)
Square roots and trigonometry are computed in Decimal (50 digits) and published to 1e-9 with "rounded": true.
Bounds (input validation, not design limits): % in [0, 1000], deg in [0, 85].
"""
from decimal import Decimal, localcontext, ROUND_HALF_UP
from fractions import Fraction as F

import construction_math as cm
import evidence

CONTRACT = "construction.roof.planes"
CONTRACT_VERSION = "0.1.0"
STATUS = "EXPERIMENTAL"
Abstain = cm.Abstain
LIMITATIONS = ["plane surfaces only: curved, conical and warped roofs are not modelled",
               "projected area must be the horizontal projection of ONE plane at ONE slope (hips/valleys: split into planes)",
               "overhangs, ridge/hip/valley lengths and covering laps are not added"]
Q = Decimal("1e-9")


def _pi():
    with localcontext() as c:
        c.prec = 60
        # Machin: pi = 16 atan(1/5) - 4 atan(1/239)
        def atan_inv(x):
            x = Decimal(x); t = s = 1 / x; n, sign, x2 = 1, 1, x * x
            while True:
                t /= x2; n += 2; sign = -sign; term = sign * t / n
                if abs(term) < Decimal("1e-58"): return s
                s += term
        return 16 * atan_inv(5) - 4 * atan_inv(239)


def _cos_sin(theta):
    with localcontext() as c:
        c.prec = 60
        cs, sn, term_c, term_s, n = Decimal(1), theta, Decimal(1), theta, 0
        while True:
            n += 2
            term_c = -term_c * theta * theta / ((n - 1) * n)
            term_s = -term_s * theta * theta / (n * (n + 1))
            cs += term_c; sn += term_s
            if abs(term_c) < Decimal("1e-58") and abs(term_s) < Decimal("1e-58"): return cs, sn


def compute(req):
    try:
        if not isinstance(req, dict): raise Abstain("invalid_request", "the request must be a JSON object")
        planes = req.get("planes")
        if not isinstance(planes, list) or not 1 <= len(planes) <= 100: raise Abstain("missing_planes", "planes: 1..100", "planes")
        out, ids = [], set()
        for i, p in enumerate(planes):
            f = "planes[%d]" % i
            if not isinstance(p, dict): raise Abstain("invalid_request", f + " must be an object", f)
            pid = str(p.get("id") or "plane%d" % i)[:40]
            if pid in ids: raise Abstain("duplicate_plane_id", "plane ids must be unique", f)
            ids.add(pid)
            if "projected_m2" not in p: raise Abstain("missing_area", f + ".projected_m2 required", f)
            A = F(cm._number(p["projected_m2"], f + ".projected_m2"))
            if not F(0) < A <= 10 ** 6: raise Abstain("out_of_bounds", f + ".projected_m2 outside (0, 1e6]", f)
            sl = p.get("slope")
            if not isinstance(sl, dict) or "value" not in sl: raise Abstain("missing_slope", f + ".slope {value, unit % | deg}: no default slope", f)
            unit = str(sl.get("unit") or "").strip().lower()
            if unit not in ("%", "deg"): raise Abstain("unit_unknown", f + ".slope.unit: % or deg", f)
            v = F(cm._number(sl["value"], f + ".slope.value"))
            if unit == "%" and not 0 <= v <= 1000: raise Abstain("out_of_bounds", f + ".slope outside [0, 1000] %", f)
            if unit == "deg" and not 0 <= v <= 85: raise Abstain("out_of_bounds", f + ".slope outside [0, 85] deg", f)
            run = F(cm._length(p["run"], f + ".run")[0]) if "run" in p else None
            with localcontext() as c:
                c.prec = 50
                Ad = Decimal(A.numerator) / Decimal(A.denominator)
                if unit == "%":
                    pp = Decimal(v.numerator) / Decimal(v.denominator) / 100
                    factor = (1 + pp * pp).sqrt(); tan = pp
                else:
                    th = Decimal(v.numerator) / Decimal(v.denominator) * _pi() / 180
                    cs, sn = _cos_sin(th); factor = 1 / cs; tan = sn / cs
                exact = (unit == "%" and v == 0) or (unit == "deg" and v == 0)
                true = Ad * factor
                row = {"id": pid, "projected_m2": cm._out(A), "slope": {"value": cm._out(v), "unit": unit},
                       "factor": str(factor.quantize(Q, rounding=ROUND_HALF_UP)),
                       "true_area_m2": str(true.quantize(Q, rounding=ROUND_HALF_UP)), "rounded": not exact,
                       "evidence": evidence.value_class(p.get("source"))}
                if run is not None:
                    Rd = Decimal(run.numerator) / Decimal(run.denominator)
                    row["run_m"] = cm._out(run)
                    row["rise_m"] = str((Rd * tan).quantize(Q, rounding=ROUND_HALF_UP))
                    row["slope_length_m"] = str((Rd * factor).quantize(Q, rounding=ROUND_HALF_UP))
            out.append(row)
        res = {"ok": True, "contract": CONTRACT, "contract_version": CONTRACT_VERSION, "status": STATUS, "planes": out,
               "total_true_area_m2": str(sum(Decimal(r["true_area_m2"]) for r in out)),
               "evidence_basis": evidence.weakest([r["evidence"] for r in out]), "limitations": LIMITATIONS}
        v = verify(res)
        res["validation"] = v
        if not v["passed"]: raise Abstain("validation_failed", "independent check failed: " + "; ".join(v["failures"]))
        return res
    except Abstain as e:
        return dict(cm._abstain(e), contract=CONTRACT, contract_version=CONTRACT_VERSION)


def verify(res):
    """Algebraic checks independent of the series: (true/projected)^2 = 1 + p^2 for %; for degrees,
    (projected/true)^2 + (projected/true x tan)^2 = 1 i.e. cos^2 + sin^2 = 1 with sin from rise/slope_length when a run is
    given; true >= projected; rise^2 + run^2 = slope_length^2."""
    fails = []
    with localcontext() as c:
        c.prec = 40
        tol = Decimal("1e-6")
        for r in res["planes"]:
            A, T = Decimal(r["projected_m2"]), Decimal(r["true_area_m2"])
            if T < A - tol: fails.append("plane %s true < projected" % r["id"])
            if r["slope"]["unit"] == "%":
                p = Decimal(r["slope"]["value"]) / 100
                if abs((T / A) ** 2 - (1 + p * p)) > tol: fails.append("plane %s slope factor" % r["id"])
            if "run_m" in r:
                R, H, S = Decimal(r["run_m"]), Decimal(r["rise_m"]), Decimal(r["slope_length_m"])
                if abs(R * R + H * H - S * S) > tol * max(Decimal(1), S * S): fails.append("plane %s pythagoras" % r["id"])
                if R and abs(S / R - T / A) > tol: fails.append("plane %s length/area factor" % r["id"])
            if r["slope"]["unit"] == "deg" and "run_m" not in r:
                cos = A / T
                if not (0 < cos <= 1): fails.append("plane %s cosine range" % r["id"])
    return {"passed": not fails, "failures": fails, "algebraic_checks": True}
