"""Linear framing: members at a declared spacing along a run, and continuous lines, cut from declared stock lengths.
Covers metal studs/tracks (drywall), ceiling furring and hangers' lines, timber joists, rafters, battens. EXPERIMENTAL,
stdlib only, exact Fractions. No spacing, stock length, layout convention or waste is built in.

Input: {"runs": [{"id", "length", "source",
                  "spaced": {"spacing", "end_members": true|false, "member_length", "stock_length", "kerf"?} ?,
                  "lines":  {"count", "stock_length", "joins_allowed": true|false} ?}],
        "waste_pct": explicit}
Formulas (run length L, spacing s):
  positions = 0, s, 2s, ... < L, plus L       ->  n = ceil(L/s) + 1           (end_members true)
  interior positions only (0 < k s < L)       ->  n = ceil(L/s) - 1           (end_members false)
  pieces per stock bar = floor((stock + kerf) / (member + kerf)); bars = ceil(n x (1 + waste) / pieces per bar)
  lines: total = count x L;  joins allowed: bars = ceil(total x (1 + waste) / stock)
                             no joins: each line needs ceil(L / stock) bars and L <= stock is required... (refused if L > stock)
"""
from decimal import Decimal, localcontext
from fractions import Fraction as F

import construction_math as cm
import evidence

CONTRACT = "construction.framing.linear"
CONTRACT_VERSION = "0.1.0"
STATUS = "EXPERIMENTAL"
Abstain = cm.Abstain
MAX_RUNS = 200
LIMITATIONS = ["straight runs only; openings, corners, junctions and extra members around openings must be modelled as runs by the caller",
               "cutting: identical pieces per bar, no mixed nesting across runs",
               "no spacing, stock length, layout convention or waste is assumed"]


def _len(q, f, lo, hi):
    x = F(cm._length(q, f)[0])
    if not lo <= x <= hi: raise Abstain("out_of_bounds", "%s outside [%s, %s] m" % (f, lo, hi), f)
    return x


def _ceil(x): return int(-(-x // 1))


def compute(req):
    try:
        if not isinstance(req, dict): raise Abstain("invalid_request", "the request must be a JSON object")
        runs = req.get("runs")
        if not isinstance(runs, list) or not 1 <= len(runs) <= MAX_RUNS: raise Abstain("missing_runs", "runs: 1..%d" % MAX_RUNS, "runs")
        if "waste_pct" not in req: raise Abstain("missing_waste", "waste_pct: explicit ('0' if none)", "waste_pct")
        waste = F(cm._number(req["waste_pct"], "waste_pct"))
        if not 0 <= waste <= 100: raise Abstain("out_of_bounds", "waste_pct outside [0, 100]", "waste_pct")
        k = (100 + waste) / 100
        out, ids = [], set()
        for i, r in enumerate(runs):
            f = "runs[%d]" % i
            if not isinstance(r, dict): raise Abstain("invalid_request", f + " must be an object", f)
            rid = str(r.get("id") or "run%d" % i)[:40]
            if rid in ids: raise Abstain("duplicate_run_id", "run ids must be unique", f)
            ids.add(rid)
            if "length" not in r: raise Abstain("missing_length", f + ".length required", f)
            L = _len(r["length"], f + ".length", F(1, 100), F(1000))
            cls = evidence.value_class(r.get("source"))
            if not r.get("spaced") and not r.get("lines"): raise Abstain("invalid_request", f + ": give spaced and/or lines", f)
            row = {"id": rid, "length_m": cm._out(L), "evidence": evidence.weakest([cls] + (["estimated"] if waste else []))}
            sp = r.get("spaced")
            if sp is not None:
                g = f + ".spaced"
                if not isinstance(sp, dict): raise Abstain("invalid_request", g + " must be an object", g)
                for key in ("spacing", "member_length", "stock_length"):
                    if key not in sp: raise Abstain("missing_" + key, "%s.%s required (no default)" % (g, key), g)
                if not isinstance(sp.get("end_members"), bool): raise Abstain("missing_layout_convention", g + ".end_members true|false: members at both ends or interior only?", g)
                s = _len(sp["spacing"], g + ".spacing", F(1, 100), F(20))
                ml = _len(sp["member_length"], g + ".member_length", F(1, 100), F(30))
                st = _len(sp["stock_length"], g + ".stock_length", F(1, 100), F(30))
                kerf = _len(sp["kerf"], g + ".kerf", F(0), F(1, 20)) if "kerf" in sp else F(0)
                if ml > st: raise Abstain("member_longer_than_stock", g + ": member_length exceeds stock_length (splices not modelled)", g)
                q = L / s
                c = _ceil(q)
                n = c + 1 if sp["end_members"] else max(c - 1, 0)
                ppb = int((st + kerf) // (ml + kerf))
                need = n * k
                bars = _ceil(need / ppb) if n else 0
                row["spaced"] = {"spacing_m": cm._out(s), "end_members": sp["end_members"], "members": n, "member_length_m": cm._out(ml),
                                 "member_total_m": cm._out(n * ml), "pieces_per_bar": ppb, "stock_length_m": cm._out(st), "kerf_m": cm._out(kerf),
                                 "with_waste_members": cm._out(need), "bars": bars}
            ln = r.get("lines")
            if ln is not None:
                g = f + ".lines"
                if not isinstance(ln, dict) or "stock_length" not in ln or not isinstance(ln.get("joins_allowed"), bool):
                    raise Abstain("missing_line_layout", g + ": {count, stock_length, joins_allowed true|false}", g)
                cnt = cm._count(ln.get("count"), g + ".count")
                st = _len(ln["stock_length"], g + ".stock_length", F(1, 100), F(30))
                total = cnt * L
                if ln["joins_allowed"]: bars = _ceil(total * k / st)
                else:
                    if L > st: raise Abstain("line_longer_than_stock", g + ": the run exceeds the stock length and joins are not allowed", g)
                    per_bar = int(st // L)
                    bars = _ceil(cnt * k / per_bar)
                row["lines"] = {"count": cnt, "total_m": cm._out(total), "with_waste_m": cm._out(total * k), "stock_length_m": cm._out(st),
                                "joins_allowed": ln["joins_allowed"], "bars": bars}
            out.append(row)
        res = {"ok": True, "contract": CONTRACT, "contract_version": CONTRACT_VERSION, "status": STATUS, "waste_pct": cm._out(waste),
               "runs": out, "totals": {"members": sum(r.get("spaced", {}).get("members", 0) for r in out),
                                       "bars": sum(r.get("spaced", {}).get("bars", 0) + r.get("lines", {}).get("bars", 0) for r in out)},
               "evidence_basis": evidence.weakest([r["evidence"] for r in out]), "limitations": LIMITATIONS}
        v = verify(res)
        res["validation"] = v
        if not v["passed"]: raise Abstain("validation_failed", "independent check failed: " + "; ".join(v["failures"]))
        return res
    except Abstain as e:
        return dict(cm._abstain(e), contract=CONTRACT, contract_version=CONTRACT_VERSION)


def verify(res):
    """Different formulation: enumerate the member positions explicitly (Decimal) instead of the ceil formula; check bar
    capacity brackets."""
    fails = []
    with localcontext() as c:
        c.prec = 40
        w = (100 + Decimal(res["waste_pct"])) / 100
        for r in res["runs"]:
            L = Decimal(r["length_m"])
            sp = r.get("spaced")
            if sp:
                s, pos, x = Decimal(sp["spacing_m"]), [], Decimal(0)
                while x < L and len(pos) <= 100000: pos.append(x); x += s
                pos.append(L)
                n = len(pos) if sp["end_members"] else len([p for p in pos if 0 < p < L])
                if n != sp["members"]: fails.append("run %s member enumeration" % r["id"])
                ppb, need = sp["pieces_per_bar"], sp["members"] * w
                st, ml, kf = Decimal(sp["stock_length_m"]), Decimal(sp["member_length_m"]), Decimal(sp["kerf_m"])
                if not (ppb * ml + (ppb - 1) * kf <= st < (ppb + 1) * ml + ppb * kf): fails.append("run %s pieces per bar" % r["id"])
                if sp["members"] and not ((sp["bars"] - 1) * ppb < need <= sp["bars"] * ppb): fails.append("run %s bars bracket" % r["id"])
            ln = r.get("lines")
            if ln:
                st, tot = Decimal(ln["stock_length_m"]), ln["count"] * L * w
                if ln["joins_allowed"] and not ((ln["bars"] - 1) * st < tot <= ln["bars"] * st): fails.append("run %s line bars bracket" % r["id"])
                if not ln["joins_allowed"] and ln["bars"] * st < ln["count"] * L: fails.append("run %s line capacity" % r["id"])
    return {"passed": not fails, "failures": fails, "enumerated_positions": True}
