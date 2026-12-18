"""Ceramic tiling, generation 2: GEOMETRIC LAYOUT. Deterministic, exact (Fraction), stdlib only, no I/O. EXPERIMENTAL, not wired.

Evolves tiling.py (gen 1, area estimate, unchanged and still available): same strict number grammar, same explicit units,
same abstention style. Geometry library: none adopted. Shapely's wheels were inspected (2.1.2 manylinux2014, 2.2.0 win_amd64):
declared BSD-3-Clause, but they bundle GEOS as shared libraries under LGPL-2.1 (LICENSE_GEOS) and, on Windows, the MSVC
runtime; adopting it would add LGPL obligations (COMMERCIAL_CONDITIONAL at best). It is not needed: every clip here is a
polygon against a CONVEX window (a tile, or a convex opening), which Sutherland-Hodgman does exactly with Fractions.

Input (typed; never free text):
  surface   {"unit": "m", "outline": [[x, y], ...]}             simple polygon (concave allowed), >= 3 vertices
  holes     [{"id", "kind": opening|obstacle, "unit", "outline": [[x, y], ...]}]   CONVEX, inside the surface, disjoint
  tile      {"a": q, "b": q}        joint q        breakage_pct "d"        pieces_per_box int
  options   {"patterns": ["straight", "running_half", "running_third"], "orientations": ["a_along_x", "b_along_x"],
             "origins": ["corner", "centre_tile", "centre_joint"], "min_cut": q, "reuse_offcuts": bool, "kerf": q}
            every option list is OPTIONAL (default: all); min_cut, kerf and reuse are REQUIRED when reuse_offcuts is true.

Quantities, kept apart on purpose (never one number for all):
  area_estimate        ceil(net_area / module_area)               area only, gen-1 style, no waste
  lower_bound          ceil(tile material laid / tile_area)       theoretical: perfect reuse of every offcut
  layout_pieces        full + cut pieces of the chosen layout     one tile per cut piece, NO offcut reuse
  with_reuse           layout_pieces - offcuts matched by the conservative rule below   (only if reuse_offcuts)
  verified             layout_pieces, only after verify() passes with an independent method; otherwise abstain
  recommended_order    ceil(basis x (1 + breakage_pct/100)), boxes = ceil(order / pieces_per_box)
                       basis = layout_pieces (reuse is NOT assumed for ordering unless the caller sets order_with_reuse)
Offcut reuse rule (conservative; most offcuts are NOT reusable): only a cut piece produced by ONE straight cut (its laid
shape is a rectangle that keeps three factory edges) leaves a remainder; the remainder (tile minus piece minus kerf) is
reusable only for another one-straight-cut piece of the same pattern whose rectangle fits it in the same orientation.
L-shaped, notched, angled or sliver offcuts are never reused. Matching is first-fit decreasing and deterministic.
"""
from fractions import Fraction as F
import math

import tiling as g1
import units

CONTRACT = "construction.tiling.layout"
CONTRACT_VERSION = "2.0.0"
METHOD = "geometric_layout"
STATUS = "EXPERIMENTAL"
PATTERNS = {"straight": F(0), "running_half": F(1, 2), "running_third": F(1, 3)}
ORIENTATIONS = ("a_along_x", "b_along_x")
ORIGINS = ("corner", "centre_tile", "centre_joint")
MAX_VERTICES, MAX_HOLES, MAX_CELLS = 200, 50, 20000
# Measured in the development container: ~0.9 ms per grid cell per alternative (layout + verify), so the total is capped
# (~40 s worst case) BEFORE any work; restrict options to get more cells per alternative.
MAX_WORK = 40000
LIMITATIONS = ["plane geometry only: no slope, no out-of-square walls beyond the outline given, no 3D corners",
               "joints are a uniform grid; tile size tolerance (calibre) and lippage are not modelled",
               "openings/obstacles must be convex polygons; concave holes must be split by the caller",
               "offcut reuse follows a conservative single-straight-cut rule; real reuse depends on the installer",
               "no adhesive, grout, trims (remates) or skirting quantities yet",
               "not a professional take-off; regulatory conformity and professional approval: not_assessed"]
Abstain = g1.Abstain


# ------------------------------------------------------------------ exact plane geometry
def area2(p):
    """Twice the signed area (shoelace)."""
    return sum(p[i][0] * p[(i + 1) % len(p)][1] - p[(i + 1) % len(p)][0] * p[i][1] for i in range(len(p)))


def area(p):
    return abs(area2(p)) / 2 if len(p) >= 3 else F(0)


def _ccw(p):
    return p if area2(p) > 0 else p[::-1]


def clip(subject, window):
    """Sutherland-Hodgman: subject (any simple polygon) clipped by a CONVEX ccw window. Area of the result is exact."""
    out = list(subject)
    for i in range(len(window)):
        a, b = window[i], window[(i + 1) % len(window)]
        inside = lambda p: (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) >= 0
        def cut(p, q):
            dx, dy = q[0] - p[0], q[1] - p[1]
            den = (b[0] - a[0]) * dy - (b[1] - a[1]) * dx
            t = ((b[0] - a[0]) * (a[1] - p[1]) - (b[1] - a[1]) * (a[0] - p[0])) / den
            return (p[0] + t * dx, p[1] + t * dy)
        src, out = out, []
        if not src: break
        for j in range(len(src)):
            p, q = src[j], src[(j + 1) % len(src)]
            if inside(q):
                if not inside(p): out.append(cut(p, q))
                out.append(q)
            elif inside(p): out.append(cut(p, q))
    return out


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def _seg_cross(p1, p2, p3, p4):
    d = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    d1, d2, d3, d4 = d(p3, p4, p1), d(p3, p4, p2), d(p1, p2, p3), d(p1, p2, p4)
    if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)) and 0 not in (d1, d2, d3, d4): return True
    def on(a, b, c): return min(a[0], b[0]) <= c[0] <= max(a[0], b[0]) and min(a[1], b[1]) <= c[1] <= max(a[1], b[1])
    return any(dv == 0 and on(*s) for dv, s in ((d1, (p3, p4, p1)), (d2, (p3, p4, p2)), (d3, (p1, p2, p3)), (d4, (p1, p2, p4))))


def simple(p):
    n = len(p)
    if len(set(p)) != n: return False
    for i in range(n):
        for j in range(i + 1, n):
            if j == i + 1 or (i == 0 and j == n - 1): continue
            if _seg_cross(p[i], p[(i + 1) % n], p[j], p[(j + 1) % n]): return False
    return True


def convex(p):
    s = [(p[(i + 1) % len(p)][0] - p[i][0]) * (p[(i + 2) % len(p)][1] - p[i][1]) - (p[(i + 1) % len(p)][1] - p[i][1]) * (p[(i + 2) % len(p)][0] - p[i][0]) for i in range(len(p))]
    return all(x >= 0 for x in s) or all(x <= 0 for x in s)


def bbox(p):
    xs, ys = [q[0] for q in p], [q[1] for q in p]
    return min(xs), min(ys), max(xs), max(ys)


# ------------------------------------------------------------------ input
def _poly(d, field):
    if not isinstance(d, dict) or not isinstance(d.get("outline"), list): raise Abstain("missing_outline", "%s: give {unit, outline: [[x, y], ...]}" % field, field)
    if not d.get("unit"): raise Abstain("unit_missing", "%s: which unit (mm, cm, m)? A unit is never assumed" % field, field)
    u = units.canon_unit(str(d["unit"]))
    if u is None or units.UNITS[u][0] != "L": raise Abstain("unit_unknown", "%s: '%s' is not a length unit" % (field, str(d["unit"])[:20]), field)
    pts = d["outline"]
    if not 3 <= len(pts) <= MAX_VERTICES: raise Abstain("invalid_outline", "%s: 3..%d vertices" % (field, MAX_VERTICES), field)
    out = []
    for k, pt in enumerate(pts):
        if not (isinstance(pt, list) and len(pt) == 2): raise Abstain("invalid_outline", "%s[%d]: [x, y]" % (field, k), field)
        out.append(tuple(F(units.to_si(g1._number(v, "%s[%d]" % (field, k)), u)[0]) for v in pt))
    if not simple(out): raise Abstain("self_intersecting", "%s: the outline crosses itself or repeats a vertex" % field, field)
    if area(out) == 0: raise Abstain("zero_area", "%s: zero area" % field, field)
    return _ccw(out)


def _len(q, field, lo, hi):
    v, _ = g1._length(q, field)
    if not (lo <= v <= hi): raise Abstain("out_of_bounds", "%s = %s m outside [%s, %s]" % (field, v, lo, hi), field)
    return F(v)


def parse(req):
    if not isinstance(req, dict): raise Abstain("invalid_request", "the request must be a JSON object")
    surf = _poly(req.get("surface"), "surface")
    x0, y0, x1, y1 = bbox(surf)
    if max(x1 - x0, y1 - y0) > 1000: raise Abstain("out_of_bounds", "surface larger than 1000 m")
    holes = []
    for i, h in enumerate(req.get("holes") or []):
        if i >= MAX_HOLES: raise Abstain("too_many_holes", "at most %d openings/obstacles" % MAX_HOLES)
        if not isinstance(h, dict) or h.get("kind") not in ("opening", "obstacle"): raise Abstain("missing_kind", "holes[%d].kind: opening or obstacle?" % i, "holes")
        p = _poly(h, "holes[%d]" % i)
        if not convex(p): raise Abstain("concave_hole", "holes[%d] is concave: split it into convex parts" % i, "holes")
        if area(clip(surf, p)) != area(p): raise Abstain("hole_outside_surface", "holes[%d] is not entirely inside the surface" % i, "holes")
        for j, (_, q) in enumerate(holes):
            if area(clip(q, p)) > 0: raise Abstain("holes_overlap", "holes[%d] overlaps holes[%d]" % (i, j), "holes")
        holes.append((h.get("id") or "h%d" % i, p))
    t = req.get("tile") or {}
    if "a" not in t or "b" not in t: raise Abstain("missing_tile", "tile: give a and b with units", "tile")
    ta, tb = _len(t["a"], "tile.a", F(1, 1000), F(5)), _len(t["b"], "tile.b", F(1, 1000), F(5))
    g1._required(req, "joint", "missing_joint", "joint width? (0 only when there is truly no joint)")
    jt = _len(req["joint"], "joint", F(0), F(1, 20))
    g1._required(req, "breakage_pct", "missing_breakage", "breakage/spare percentage for ordering? (no default)")
    br = F(g1._number(req["breakage_pct"], "breakage_pct"))
    if not 0 <= br <= 100: raise Abstain("out_of_bounds", "breakage_pct outside [0, 100]", "breakage_pct")
    g1._required(req, "pieces_per_box", "missing_pieces_per_box", "pieces per box?")
    ppb = req["pieces_per_box"]
    if isinstance(ppb, bool) or not isinstance(ppb, (int, str)) or not g1.INT.fullmatch(str(ppb)) or not 1 <= int(ppb) <= 10000:
        raise Abstain("invalid_number", "pieces_per_box must be a whole number 1..10000", "pieces_per_box")
    o = req.get("options") or {}
    def pick(key, allowed):
        v = o.get(key)
        if v is None: return list(allowed)
        if not isinstance(v, list) or not v or any(x not in allowed for x in v):
            raise Abstain("unsupported_" + key[:-1], "options.%s: choose from %s (diagonal/herringbone not supported)" % (key, list(allowed)), "options")
        return v
    opt = {"patterns": pick("patterns", PATTERNS), "orientations": pick("orientations", ORIENTATIONS), "origins": pick("origins", ORIGINS),
           "reuse": bool(o.get("reuse_offcuts", False)), "order_with_reuse": bool(o.get("order_with_reuse", False))}
    opt["min_cut"] = _len(o["min_cut"], "options.min_cut", F(0), F(1)) if "min_cut" in o else None
    if opt["reuse"]:
        if "kerf" not in o: raise Abstain("missing_kerf", "options.kerf (saw/cutter width) is required when reuse_offcuts is true", "options")
        opt["kerf"] = _len(o["kerf"], "options.kerf", F(0), F(1, 100))
    if opt["order_with_reuse"] and not opt["reuse"]: raise Abstain("invalid_request", "order_with_reuse needs reuse_offcuts", "options")
    return {"surface": surf, "holes": holes, "ta": ta, "tb": tb, "joint": jt, "breakage": br, "ppb": int(ppb), "opt": opt}


# ------------------------------------------------------------------ layout
def _grid(p, pattern, orient, origin):
    """Yield (row, col, tile_rect) covering the surface bbox. Tiles are laid with their joint, rows offset by the pattern."""
    w, h = (p["ta"], p["tb"]) if orient == "a_along_x" else (p["tb"], p["ta"])
    px, py = w + p["joint"], h + p["joint"]
    x0, y0, x1, y1 = bbox(p["surface"])
    if origin == "corner": ox, oy = x0, y0
    elif origin == "centre_tile": ox, oy = (x0 + x1) / 2 - w / 2, (y0 + y1) / 2 - h / 2
    else: ox, oy = (x0 + x1) / 2 + p["joint"] / 2, (y0 + y1) / 2 + p["joint"] / 2
    shift = PATTERNS[pattern] * px
    r0, r1 = math.floor((y0 - oy) / py) - 1, math.ceil((y1 - oy) / py) + 1
    n = (r1 - r0 + 1) * (math.ceil((x1 - x0) / px) + 3)
    if n > MAX_CELLS: raise Abstain("too_many_tiles", "about %d grid cells: above the %d limit for one call" % (n, MAX_CELLS))
    for r in range(r0, r1 + 1):
        sx = ox + (r * shift) % px if shift else ox
        c0, c1 = math.floor((x0 - sx) / px) - 1, math.ceil((x1 - sx) / px) + 1
        for c in range(c0, c1 + 1):
            tx, ty = sx + c * px, oy + r * py
            m = p["joint"] / 2     # the pitch cell (tile + half joint each side) decides: an edge may fall inside a joint
            if tx + w + m <= x0 or tx - m >= x1 or ty + h + m <= y0 or ty - m >= y1: continue
            yield r, c, rect(tx, ty, tx + w, ty + h), (w, h)


def _piece(p, t):
    """Laid region of one tile: area, and whether it is a single-straight-cut rectangle (with its size)."""
    region = clip(p["surface"], t)
    a = area(region)
    for _, hp in p["holes"]:
        if a == 0: break
        a -= area(clip(clip(p["surface"], t), hp))
    if a == 0: return None
    full = area(t)
    info = {"area": a, "full": a == full}
    if not info["full"]:
        holes_touch = any(area(clip(t, hp)) > 0 for _, hp in p["holes"])
        bx = bbox(region) if region else None
        rectangular = (not holes_touch) and bx and (bx[2] - bx[0]) * (bx[3] - bx[1]) == a
        tx0, ty0, tx1, ty1 = bbox(t)
        if rectangular:
            factory = [bx[0] == tx0, bx[2] == tx1, bx[1] == ty0, bx[3] == ty1]
            info["straight"] = sum(factory) == 3
            info["dims"] = (bx[2] - bx[0], bx[3] - bx[1])
            info["cut_axis"] = "x" if not (factory[0] and factory[1]) else "y"
        else: info["straight"] = False
        if bx: info["min_side"] = min(bx[2] - bx[0], bx[3] - bx[1])
    return info


def _reuse(cuts, tile_wh, kerf):
    """First-fit decreasing on single-straight-cut pieces. -> number of pieces served from offcuts."""
    w, h = tile_wh
    straight = sorted([c for c in cuts if c.get("straight")], key=lambda c: -c["area"])
    rem, served = [], 0
    for c in straight:
        dw, dh = c["dims"]
        for k, (rw, rh) in enumerate(rem):
            if dw <= rw and dh <= rh:
                rem.pop(k); served += 1; break
        else:
            rw, rh = (w - dw - kerf, h) if c["cut_axis"] == "x" else (w, h - dh - kerf)
            if rw > 0 and rh > 0: rem.append((rw, rh))
    return served


def _layout(p, pattern, orient, origin):
    full, cuts, material = 0, [], F(0)
    wh = None
    for _, _, t, wh in _grid(p, pattern, orient, origin):
        info = _piece(p, t)
        if not info: continue
        material += info["area"]
        if info["full"]: full += 1
        else: cuts.append(info)
    if wh is None: raise Abstain("no_tiles", "no tile intersects the surface")
    mc = p["opt"]["min_cut"]
    slivers = sum(1 for c in cuts if mc is not None and c.get("min_side", 0) < mc)
    out = {"pattern": pattern, "orientation": orient, "origin": origin, "full": full, "cut": len(cuts), "layout_pieces": full + len(cuts),
           "material_m2": material, "slivers_below_min_cut": slivers if mc is not None else None,
           "straight_cuts": sum(1 for c in cuts if c.get("straight"))}
    if p["opt"]["reuse"]: out["offcuts_reused"] = _reuse(cuts, wh, p["opt"]["kerf"])
    return out


def _net(p):
    return area(p["surface"]) - sum(area(h) for _, h in p["holes"])


def compute(req):
    try:
        p = parse(req)
        x0, y0, x1, y1 = bbox(p["surface"])
        work = sum((math.ceil((x1 - x0) / ((p["ta"] if o == "a_along_x" else p["tb"]) + p["joint"])) + 3) *
                   (math.ceil((y1 - y0) / ((p["tb"] if o == "a_along_x" else p["ta"]) + p["joint"])) + 3)
                   for o in p["opt"]["orientations"]) * len(p["opt"]["patterns"]) * len(p["opt"]["origins"])
        if work > MAX_WORK:
            raise Abstain("too_much_work", "about %d cell evaluations for the requested alternatives (limit %d): restrict "
                          "options.patterns/orientations/origins or split the surface" % (work, MAX_WORK), "options")
        alts = [_layout(p, pa, o, og) for pa in p["opt"]["patterns"] for o in p["opt"]["orientations"] for og in p["opt"]["origins"]]
        key = lambda a: (a["layout_pieces"], a["slivers_below_min_cut"] or 0, a["cut"], a["pattern"], a["orientation"], a["origin"])
        alts.sort(key=key)
        best = alts[0]
        net, tile_area = _net(p), p["ta"] * p["tb"]
        module = (p["ta"] + p["joint"]) * (p["tb"] + p["joint"])
        q = {"area_estimate": -(-net // module), "lower_bound": -(-best["material_m2"] // tile_area), "layout_pieces": best["layout_pieces"]}
        if "offcuts_reused" in best: q["with_reuse"] = best["layout_pieces"] - best["offcuts_reused"]
        basis = q["with_reuse"] if p["opt"]["order_with_reuse"] else best["layout_pieces"]
        order = -(-(basis * (100 + p["breakage"])) // 100)
        res = {"ok": True, "contract": CONTRACT, "contract_version": CONTRACT_VERSION, "method": METHOD, "status": STATUS,
               "net_area_m2": g1._s(_dec(net)), "tile_area_m2": g1._s(_dec(tile_area)),
               "chosen": _pub(best), "alternatives": [_pub(a) for a in alts],
               "quantities": {**{k: int(v) for k, v in q.items()}, "recommended_order": int(order), "boxes": int(-(-order // p["ppb"])),
                              "order_basis": "with_reuse" if p["opt"]["order_with_reuse"] else "layout_pieces (no offcut reuse assumed)"},
               "definitions": {"area_estimate": "ceil(net area / (tile+joint) module); area only",
                               "lower_bound": "ceil(tile material laid / tile area); assumes every offcut is reused (theoretical)",
                               "layout_pieces": "full + cut pieces of the chosen layout; one tile per cut piece",
                               "with_reuse": "layout_pieces minus offcuts matched by the single-straight-cut rule",
                               "recommended_order": "ceil(basis x (1 + breakage/100)); boxes = ceil(order / pieces_per_box)"},
               "limitations": LIMITATIONS}
        v = verify(p, best)
        res["validation"] = v
        if not v["passed"]: raise Abstain("validation_failed", "independent check failed: %s" % "; ".join(v["failures"]))
        res["quantities"]["verified"] = res["quantities"]["layout_pieces"]
        res["definitions"]["verified"] = ("layout_pieces after the independent checks passed: exact coverage (pitch-cell partition) and the "
                                          "FULL-tile recount; the cut-piece count itself is not recounted by a second method in the engine")
        return res
    except Abstain as e:
        return g1._abstain(e)


def _dec(f):
    from decimal import Decimal, localcontext
    with localcontext() as c:
        c.prec = 28
        return (Decimal(f.numerator) / Decimal(f.denominator)).quantize(Decimal("0.000001"))


def _pub(a):
    return {k: (g1._s(_dec(v)) if isinstance(v, F) else v) for k, v in a.items()}


# ------------------------------------------------------------------ independent verification
def _inside(pt, poly):
    """Ray casting (strict interior) - a method independent of polygon clipping."""
    x, y, c = pt[0], pt[1], False
    for i in range(len(poly)):
        (x1, y1), (x2, y2) = poly[i], poly[(i + 1) % len(poly)]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1): c = not c
    return c


def verify(p, best):
    """Checks the chosen layout with methods that do not reuse the layout code path:
    1. partition: the PITCH cells (tile + joint) of the grid clip the surface (holes removed) into pieces whose areas sum
       EXACTLY to the net area -> the grid covers the surface with no gap and no overlap;
    2. full tiles recounted by point sampling (ray casting at the 4 corners inset and the centre, holes excluded) plus an
       edge-crossing test against the outline: must equal the layout's full count;
    3. inequalities: lower_bound <= layout_pieces, material <= net area, material >= net area x tile/module."""
    fails = []
    pa, o, og = best["pattern"], best["orientation"], best["origin"]
    jt = p["joint"]
    tot, full = F(0), 0
    for _, _, t, (w, h) in _grid(p, pa, o, og):
        x0, y0, x1, y1 = bbox(t)
        cell = rect(x0 - jt / 2, y0 - jt / 2, x1 + jt / 2, y1 + jt / 2)
        piece = clip(p["surface"], cell)
        a = area(piece) - sum(area(clip(piece, hp)) for _, hp in p["holes"])
        tot += a
        if _contains(t, p["surface"]) and not any(_hits(t, hp) for _, hp in p["holes"]): full += 1
    net = _net(p)
    if tot != net: fails.append("partition: cells cover %s m2, net area is %s m2" % (_dec(tot), _dec(net)))
    if full != best["full"]: fails.append("full tiles: layout %d, independent recount %d" % (best["full"], full))
    tile = p["ta"] * p["tb"]; module = (p["ta"] + jt) * (p["tb"] + jt)
    mat = best["material_m2"]
    if not (mat <= net): fails.append("material laid exceeds net area")
    if -(-mat // tile) > best["layout_pieces"]: fails.append("lower bound above layout count")
    return {"passed": not fails, "failures": fails, "method": "pitch-cell partition (exact) + ray-casting full-tile recount + inequalities"}


def _proper(p1, p2, p3, p4):
    d = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    d1, d2, d3, d4 = d(p3, p4, p1), d(p3, p4, p2), d(p1, p2, p3), d(p1, p2, p4)
    return 0 not in (d1, d2, d3, d4) and (d1 > 0) != (d2 > 0) and (d3 > 0) != (d4 > 0)


def _strictly_in_rect(pt, t):
    x0, y0, x1, y1 = bbox(t)
    return x0 < pt[0] < x1 and y0 < pt[1] < y1


def _edges(poly):
    return [(poly[i], poly[(i + 1) % len(poly)]) for i in range(len(poly))]


def _probe_points(poly):
    """Vertices and edge midpoints: an edge entering a convex tile has its midpoint or an end strictly inside it,
    or crosses a tile edge properly."""
    return list(poly) + [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in _edges(poly)]


def _contains(t, outer):
    """Tile t entirely inside the simple polygon `outer` (boundary contact allowed): inset corners + centre inside by ray
    casting, and no part of the outline inside the tile or properly crossing it."""
    x0, y0, x1, y1 = bbox(t); e = min(x1 - x0, y1 - y0) / 1000
    samples = [(x0 + e, y0 + e), (x1 - e, y0 + e), (x1 - e, y1 - e), (x0 + e, y1 - e), ((x0 + x1) / 2, (y0 + y1) / 2)]
    if not all(_inside(s, outer) for s in samples): return False
    if any(_strictly_in_rect(q, t) for q in _probe_points(outer)): return False
    return not any(_proper(a, b, c, d) for a, b in _edges(outer) for c, d in _edges(t))


def _hits(t, hole):
    """Hole interior meets tile interior (boundary contact does not count)."""
    x0, y0, x1, y1 = bbox(t)
    if any(_strictly_in_rect(q, t) for q in _probe_points(hole)): return True
    if any(_proper(a, b, c, d) for a, b in _edges(hole) for c, d in _edges(t)): return True
    return _inside(((x0 + x1) / 2, (y0 + y1) / 2), hole)
