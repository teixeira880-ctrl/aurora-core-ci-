"""Linear building-services networks: pipes, ducts, conduits and cables. Route lengths from declared 3-D polylines or
segment lengths, declared drops, terminal allowances and fittings COUNTED as given; waste explicit; optional stock
lengths (pipe bars) and cable drums (each circuit on one drum, no splices). EXPERIMENTAL, stdlib only.
No slack, allowance, fitting equivalent length, sizing or pressure/voltage-drop rule is built in or computed.

systems: [{"id", "kind": "pipe"|"duct"|"conduit"|"cable", "designation", "source",
           "routes": [{"id", "unit", "points": [[x,y,z], ...]} | {"id", "segments": [lengths]}],   (for cables: one route = one circuit)
           "drops"?: [lengths], "terminal_allowance"?: {"per_end": {value, unit, source}, "ends_per_route": n},
           "fittings"?: [{"type", "count", "source"}],
           "section"?: {"shape": "rect", "width", "height"} | {"shape": "round", "diameter"}   (ducts: external surface),
           "stock"?: {"length", "joins_allowed": true}  |  "drum"?: {"length"} (cables)}],
waste_pct: explicit.
"""
from decimal import Decimal, localcontext
from fractions import Fraction as F

import construction_math as cm
import engine_kit as k
import evidence

CONTRACT = "construction.networks.linear"
CONTRACT_VERSION = "0.1.0"
STATUS = "EXPERIMENTAL"
Abstain = k.Abstain
KINDS = ("pipe", "duct", "conduit", "cable")
LIMITATIONS = ["lengths along the declared routes only: routing, clearances and supports are not designed",
               "fittings are counted as declared; no equivalent length, pressure drop, flow or voltage drop is computed",
               "a non axis-aligned segment involves a square root: given to 1e-9 m and flagged rounded",
               "cable drums: first-fit decreasing packing, each circuit on one drum (not proven optimal; lower bound reported)"]


def _route(r, f):
    if not isinstance(r, dict): raise Abstain("invalid_request", f + " must be an object", f)
    if r.get("points") is not None:
        u = r.get("unit")
        pts = r["points"]
        if not isinstance(pts, list) or not 2 <= len(pts) <= 500: raise Abstain("invalid_route", f + ".points: 2..500 points", f)
        P, rounded, L = [], False, F(0)
        for j, p in enumerate(pts):
            if not isinstance(p, list) or len(p) not in (2, 3): raise Abstain("invalid_route", "%s.points[%d]: [x, y] or [x, y, z]" % (f, j), f)
            P.append([k.length({"value": c, "unit": u}, "%s.points[%d]" % (f, j), F(-10 ** 5), F(10 ** 5)) for c in p] + ([F(0)] if len(p) == 2 else []))
        for a, b in zip(P, P[1:]):
            s, rd = k.sqrt(sum((x - y) ** 2 for x, y in zip(a, b))); L += s; rounded |= rd
        if L == 0: raise Abstain("invalid_route", f + ": zero length", f)
        return L, rounded, len(P) - 1
    seg = r.get("segments")
    if not isinstance(seg, list) or not 1 <= len(seg) <= 500: raise Abstain("invalid_route", f + ": points or segments", f)
    return sum(k.length(s, "%s.segments[%d]" % (f, j), F(1, 1000), F(10 ** 4)) for j, s in enumerate(seg)), False, len(seg)


def _system(s, i, kf):
    f = "systems[%d]" % i
    if not isinstance(s, dict): raise Abstain("invalid_request", f + " must be an object", f)
    if s.get("kind") not in KINDS: raise Abstain("unknown_kind", f + ".kind: " + " | ".join(KINDS), f)
    cls = [evidence.value_class(s.get("source"))]
    routes = s.get("routes")
    if not isinstance(routes, list) or not 1 <= len(routes) <= 500: raise Abstain("missing_routes", f + ".routes: 1..500", f)
    rr, rounded = [], False
    for j, r in enumerate(routes):
        L, rd, nseg = _route(r, "%s.routes[%d]" % (f, j)); rounded |= rd
        rr.append({"id": k.ident(r.get("id"), "route", j), "length_m": L, "segments": nseg})
    if len({r["id"] for r in rr}) != len(rr): raise Abstain("duplicate_route_id", f + ": route ids must be unique", f)
    drops = sum((k.length(d, "%s.drops[%d]" % (f, j), F(1, 1000), F(500)) for j, d in enumerate(s.get("drops") or [])), F(0))
    allow = F(0)
    ta = s.get("terminal_allowance")
    if ta is not None:
        pe, c = k.declared((ta or {}).get("per_end"), f + ".terminal_allowance.per_end", F(0), F(20), is_length=True); cls.append(c)
        ends = ta.get("ends_per_route")
        if isinstance(ends, bool) or ends not in (1, 2): raise Abstain("invalid_request", f + ".terminal_allowance.ends_per_route: 1 | 2", f)
        allow = pe * ends
    for r in rr: r["with_allowance_m"] = r["length_m"] + allow
    net = sum(r["with_allowance_m"] for r in rr) + drops
    fit = []
    for j, x in enumerate(s.get("fittings") or []):
        g = "%s.fittings[%d]" % (f, j)
        if not isinstance(x, dict) or not str(x.get("type") or "").strip(): raise Abstain("invalid_request", g + ": {type, count, source}", g)
        fit.append({"type": str(x["type"])[:60], "count": cm._count(x.get("count"), g + ".count"), "evidence": evidence.value_class(x.get("source"))})
    row = {"id": k.ident(s.get("id"), "system", i), "kind": s["kind"], "designation": str(s.get("designation") or "")[:80],
           "routes": [{"id": r["id"], "length_m": k.out(r["length_m"]), "with_allowance_m": k.out(r["with_allowance_m"]), "segments": r["segments"]} for r in rr],
           "drops_m": k.out(drops), "terminal_allowance_m_per_route": k.out(allow), "net_length_m": k.out(net),
           "with_waste_m": k.out(net * kf), "rounded": rounded, "fittings": fit}
    sec = s.get("section")
    if sec is not None:
        if s["kind"] != "duct": raise Abstain("invalid_request", f + ".section is for ducts", f)
        if sec.get("shape") == "rect":
            per = 2 * (k.length(sec.get("width"), f + ".section.width", F(1, 100), F(5)) + k.length(sec.get("height"), f + ".section.height", F(1, 100), F(5)))
            row["surface_m2"] = k.out(per * net); row["surface_rounded"] = rounded
        elif sec.get("shape") == "round":
            d = k.length(sec.get("diameter"), f + ".section.diameter", F(1, 100), F(5))
            with localcontext() as c:
                c.prec = 60
                v = k.pi() * (Decimal(d.numerator) / d.denominator) * (Decimal(net.numerator) / net.denominator)
            row["surface_m2"] = str(v.quantize(Decimal("1e-6"))); row["surface_rounded"] = True
        else: raise Abstain("invalid_request", f + ".section.shape: rect | round", f)
    if s.get("stock") is not None:
        st = s["stock"]
        sl = k.length((st or {}).get("length"), f + ".stock.length", F(1, 2), F(100))
        if st.get("joins_allowed") is not True: raise Abstain("invalid_request", f + ".stock.joins_allowed must be true (straight bars joined by fittings)", f)
        row["stock"] = {"length_m": k.out(sl), "bars": k.ceil(net * kf / sl)}
    if s.get("drum") is not None:
        if s["kind"] != "cable": raise Abstain("invalid_request", f + ".drum is for cables", f)
        dl = k.length((s["drum"] or {}).get("length"), f + ".drum.length", F(1), F(10 ** 4))
        runs = sorted(((r["with_allowance_m"] * kf, r["id"]) for r in rr), key=lambda x: (-x[0], x[1]))
        if runs[0][0] > dl: raise Abstain("circuit_longer_than_drum", f + ": circuit %s (%s m) exceeds the drum" % (runs[0][1], k.out(runs[0][0])), f)
        drums = []
        for L, rid in runs:
            for d in drums:
                if d["load"] + L <= dl: d["load"] += L; d["circuits"].append(rid); break
            else: drums.append({"load": L, "circuits": [rid]})
        row["drums"] = {"length_m": k.out(dl), "count": len(drums), "lower_bound": k.ceil(sum(x[0] for x in runs) / dl),
                        "loads": [{"load_m": k.out(d["load"]), "circuits": d["circuits"]} for d in drums]}
        if drops: row["drums"]["note"] = "drops are not assigned to circuits: give them inside each circuit route"
    row["evidence"] = evidence.weakest(cls + [x["evidence"] for x in fit])
    return row


def compute(req):
    try:
        if not isinstance(req, dict): raise Abstain("invalid_request", "the request must be a JSON object")
        sy = req.get("systems")
        if not isinstance(sy, list) or not 1 <= len(sy) <= 200: raise Abstain("missing_systems", "systems: 1..200", "systems")
        w = k.waste(req)
        rows = [_system(s, i, (100 + w) / 100) for i, s in enumerate(sy)]
        if len({r["id"] for r in rows}) != len(rows): raise Abstain("duplicate_system_id", "system ids must be unique", "systems")
        res = {"ok": True, "contract": CONTRACT, "contract_version": CONTRACT_VERSION, "status": STATUS, "waste_pct": k.out(w), "systems": rows,
               "evidence_basis": evidence.weakest([r["evidence"] for r in rows] + (["estimated"] if w else [])), "limitations": LIMITATIONS}
        res["validation"] = verify(res, req)
        if not res["validation"]["passed"]: raise Abstain("validation_failed", "independent check failed: " + "; ".join(res["validation"]["failures"]))
        return res
    except Abstain as e:
        return dict(cm._abstain(e), contract=CONTRACT, contract_version=CONTRACT_VERSION)


def verify(res, req):
    """Recompute route lengths per axis in Decimal (sqrt at 50 digits) and the net length; check bar and drum brackets."""
    fails = []
    with localcontext() as c:
        c.prec = 50
        w = (100 + Decimal(res["waste_pct"])) / 100
        for s, src in zip(res["systems"], req["systems"]):
            for r, rs in zip(s["routes"], src["routes"]):
                if rs.get("points") is not None:
                    u = {"mm": Decimal("0.001"), "cm": Decimal("0.01"), "m": Decimal(1)}.get(rs.get("unit"))
                    if u is None: continue
                    P = [[Decimal(str(x)) * u for x in p] + ([Decimal(0)] if len(p) == 2 else []) for p in rs["points"]]
                    L = sum(sum((a - b) ** 2 for a, b in zip(p, q)).sqrt() for p, q in zip(P, P[1:]))
                    if abs(L - Decimal(r["length_m"])) > Decimal("2e-6"): fails.append("route %s length" % r["id"])
            net = sum(Decimal(r["with_allowance_m"]) for r in s["routes"]) + Decimal(s["drops_m"])
            if abs(net - Decimal(s["net_length_m"])) > Decimal("1e-5"): fails.append("system %s net" % s["id"])
            if "stock" in s:
                st, b = Decimal(s["stock"]["length_m"]), s["stock"]["bars"]
                if not (b - 1) * st < net * w <= b * st + Decimal("1e-5"): fails.append("system %s bars" % s["id"])
            if "drums" in s:
                dl = Decimal(s["drums"]["length_m"])
                if any(Decimal(d["load_m"]) > dl for d in s["drums"]["loads"]) or s["drums"]["count"] < s["drums"]["lower_bound"]: fails.append("system %s drums" % s["id"])
                if sorted(x for d in s["drums"]["loads"] for x in d["circuits"]) != sorted(r["id"] for r in s["routes"]): fails.append("system %s circuits" % s["id"])
    return {"passed": not fails, "failures": fails, "method": "per-axis Decimal recomputation; capacity brackets"}
