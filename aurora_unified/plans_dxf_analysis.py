"""DXF plan ANALYSIS (Phase III): facts read from the file, then heuristic element CANDIDATES that a person must confirm.
New capability "plans.dxf.analysis"; plans.dxf.room_outline (manual selection) is unchanged. EXPERIMENTAL, stdlib only.

FACTS (read, not interpreted): header $INSUNITS / $MEASUREMENT / $DIMLFAC, layer inventory with entity counts, every
DIMENSION (defpoints 13/14, rotation 50, type 70, text 1, actual measurement 42 when the writer stored it), block
definitions' extents, INSERTs, closed LWPOLYLINEs, LINEs, TEXT.
  DIMLFAC of a dimension = its entity override (XDATA ACAD DSTYLE 144) or its DIMSTYLE's 144 (header $DIMLFAC is only
  the default for new dimensions); displayed value = measured x DIMLFAC must equal the length in drawing units, m, cm or
  mm, otherwise "display_inconsistent_with_units" (a dimension-style scale error, reported).
  measured length of a dimension = |(p2 - p1) . (cos r, sin r)| (rotated/linear) or |p2 - p1| (aligned), from the
  defpoints; when code 42 exists it must agree, otherwise "measurement_mismatch". Display text "<>" (or empty) means
  the measured value; any other text is an OVERRIDE and is compared with the measurement in drawing units, metres,
  centimetres and millimetres: no match -> "text_contradicts_geometry" (reported, never resolved by the engine).
SUGGESTED layer roles: keyword match on layer names (heuristic, unconfirmed).
CANDIDATES (only for layer roles CONFIRMED in the request, "layer_roles": {layer: wall|room|door|window|dimension|label}):
  rooms    closed LWPOLYLINE, straight edges: exact area/perimeter; label = the single TEXT inside (ray casting)
  walls    pairs of parallel LINEs whose distance is within the DECLARED wall_thickness range (no default) and whose
           projections overlap: thickness, overlapping length; a line with two equally close partners -> ambiguous
  openings INSERTs on door/window layers: width = block extent along its x axis x |x scale| (extent from LINE /
           LWPOLYLINE / ARC endpoints at multiples of 90 deg only; otherwise width unknown); host wall = the wall band
           containing the insertion point. Heights are NEVER read from a plan: they must be declared downstream.
  dimension links: a dimension whose two defpoints coincide (within the DECLARED snap tolerance) with vertices of
           one room or with endpoints on wall lines.
Every candidate carries the handles it came from; "measurement_authorized" is always false.
"""
import hashlib, re
from decimal import Decimal, localcontext
from fractions import Fraction as F

import construction_math as cm
import engine_kit as k
import plans_dxf as pd

CONTRACT = "plans.dxf.analysis"
CONTRACT_VERSION = "0.2.0"
STATUS = "EXPERIMENTAL"
Abstain = k.Abstain
ROLES = ("wall", "room", "door", "window", "dimension", "label")
KEYWORDS = {"wall": ("MURO", "PAREDE", "WALL", "MUR"), "room": ("AREA", "ESPACO", "ROOM", "ZONE", "PIECE"),
            "door": ("PORTA", "DOOR", "PORTE"), "window": ("JANELA", "WINDOW", "FENETRE", "CAIXILH"),
            "dimension": ("COTA", "DIM", "COTE"), "label": ("TEXTO", "TEXT", "LABEL", "NOME")}
NUM = re.compile(r"^\s*([0-9]+(?:[.,][0-9]+)?)\s*$")
LIMITATIONS = ["candidates are heuristics on a synthetic-tested reader: every room, wall and opening must be confirmed by a person",
               "walls only from parallel LINE pairs (no polyline walls, hatches, multilines, curved walls)",
               "openings only as block INSERTs; heights and sill levels are not in a plan and are never inferred",
               "rotated dimensions at angles other than multiples of 90 deg use Decimal trigonometry and are flagged rounded",
               "model space only; xrefs, paper-space viewports and nested blocks are not resolved"]


def _read(text):
    pairs = list(pd._pairs(text))
    if not any(c == 0 and v == "SECTION" for c, v in pairs): raise Abstain("invalid_dxf", "no DXF SECTION: not an ASCII DXF", "dxf_text")
    hdr, blocks, ents, sec, cur, blk, var, styles, ds = {}, {}, [], None, None, None, None, {}, None
    for i, (c, v) in enumerate(pairs):
        if c == 0 and v == "SECTION":
            sec = pairs[i + 1][1] if i + 1 < len(pairs) else None; cur = None; continue
        if c == 0 and v == "ENDSEC": sec = None; cur = None; continue
        if sec == "HEADER":
            if c == 9: var = v
            elif var in ("$INSUNITS", "$MEASUREMENT", "$DIMLFAC") and var not in hdr: hdr[var] = v
            continue
        if sec == "TABLES":
            if c == 0: ds = {"name": None, "dimlfac": "1"} if v == "DIMSTYLE" else None
            elif ds is not None:
                if c == 2 and ds["name"] is None: ds["name"] = v; styles[v] = ds
                elif c == 144: ds["dimlfac"] = v
            continue
        if sec == "BLOCKS":
            if c == 0:
                if v == "BLOCK": blk = {"name": None, "ents": []}; cur = None
                elif v == "ENDBLK":
                    if blk and blk["name"]: blocks[blk["name"]] = blk
                    blk = None; cur = None
                elif blk is not None: cur = {"type": v, "codes": []}; blk["ents"].append(cur)
            elif blk is not None and cur is None and c == 2 and blk["name"] is None: blk["name"] = v
            elif cur is not None: cur["codes"].append((c, v))
            continue
        if sec == "ENTITIES":
            if c == 0: cur = {"type": v, "handle": None, "layer": None, "codes": []}; ents.append(cur)
            elif cur is not None:
                if c == 5: cur["handle"] = v
                elif c == 8: cur["layer"] = v
                cur["codes"].append((c, v))
    return hdr, blocks, ents, {n: d["dimlfac"] for n, d in styles.items()}


def _xdata_dimlfac(e):
    """Per-entity override: XDATA ACAD DSTYLE {... 1070 144, 1040 value ...}."""
    cs = e["codes"]
    for i in range(len(cs) - 1):
        if cs[i] == (1070, "144") and cs[i + 1][0] == 1040: return cs[i + 1][1]
    return None


def _g(e, code, default=None):
    for c, v in e["codes"]:
        if c == code: return v
    return default


def _pt(e, cx, cy):
    x, y = _g(e, cx), _g(e, cy)
    return None if x is None or y is None else (pd._dec(x, "x"), pd._dec(y, "y"))


def _cos_sin_deg(deg):
    q = {0: (1, 0), 90: (0, 1), 180: (-1, 0), 270: (0, -1)}
    d = deg % 360
    if d in q: return F(q[d][0]), F(q[d][1]), False
    with localcontext() as c:
        c.prec = 60
        th = Decimal(d.numerator) / Decimal(d.denominator) * k.pi() / 180
        co, si = k.roof._cos_sin(th)
    return F(co.quantize(k.Q9)), F(si.quantize(k.Q9)), True


def _dims(ents, unit_m, styles):
    out = []
    for e in ents:
        if e["type"] != "DIMENSION": continue
        p1, p2 = _pt(e, 13, 23), _pt(e, 14, 24)
        if p1 is None or p2 is None: out.append({"handle": e["handle"], "layer": e["layer"], "status": "unsupported_dimension_type"}); continue
        typ = int(_g(e, 70, "0")) & 7
        rounded = False
        if typ == 0:
            co, si, rounded = _cos_sin_deg(pd._dec(_g(e, 50, "0"), "rotation"))
            meas = abs((p2[0] - p1[0]) * co + (p2[1] - p1[1]) * si)
        elif typ == 1:
            meas, rounded = k.sqrt((p2[0] - p1[0]) ** 2 + (p2[1] - p1[1]) ** 2)
        else:
            out.append({"handle": e["handle"], "layer": e["layer"], "status": "unsupported_dimension_type", "type": typ}); continue
        sty = _g(e, 3, "Standard")
        xo = _xdata_dimlfac(e)
        if xo is None and sty not in styles: out.append({"handle": e["handle"], "layer": e["layer"], "status": "unknown_dimension_style", "style": sty}); continue
        dimlfac = pd._dec(xo if xo is not None else styles[sty], "DIMLFAC")
        disp = meas * dimlfac
        row = {"style": sty, "dimlfac": k.out(dimlfac), "dimlfac_source": "entity_override" if xo is not None else "dimstyle",
               "displayed_value": k.out(disp), "handle": e["handle"], "layer": e["layer"], "kind": "aligned" if typ == 1 else "rotated", "p1": [k.out(p1[0]), k.out(p1[1])],
               "p2": [k.out(p2[0]), k.out(p2[1])], "measured_drawing_units": k.out(meas), "measured_m": k.out(meas * unit_m) if unit_m else None,
               "rounded": rounded, "_p": (p1, p2), "_m": meas}
        a42 = _g(e, 42)
        if a42 is not None:
            row["stored_measurement"] = a42
            v42 = pd._dec(a42, "42")       # writers differ on whether 42 is scaled by DIMLFAC: accept either, flag neither
            if all(abs(v42 - x) > F(1, 10 ** 6) * max(1, x) for x in (meas, disp)): row["measurement_mismatch"] = True
        txt = _g(e, 1, "")
        row["text"] = txt
        if txt in ("", "<>"):
            row["text_status"] = "measured"
            ok = [u for u, f_ in (("drawing_units", F(1)), ("m", unit_m), ("cm", unit_m * 100 if unit_m else None), ("mm", unit_m * 1000 if unit_m else None))
                  if f_ is not None and disp == meas * f_]
            row["display_scale_status"] = "displays_" + ok[0] if ok else "display_inconsistent_with_units"
        else:
            mm = NUM.match(txt.replace("<>", ""))
            if not mm: row["text_status"] = "non_numeric_override"
            else:
                tv = F(mm.group(1).replace(",", "."))
                row["text_value"] = k.out(tv)
                tol = F(1, 2) * F(10) ** -max(len(mm.group(1).replace(",", ".").partition(".")[2]), 0)   # half a unit of the last written digit
                hits = [u for u, f_ in (("drawing_units", F(1)), ("m", unit_m), ("cm", unit_m * 100 if unit_m else None), ("mm", unit_m * 1000 if unit_m else None))
                        if f_ is not None and abs(meas * f_ - tv) <= tol]
                row["text_status"] = "override_matches_" + hits[0] if hits else "text_contradicts_geometry"
        out.append(row)
    return out


def _inside(pt, poly):
    x, y = pt; c = False
    for (x1, y1), (x2, y2) in zip(poly, poly[1:] + poly[:1]):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1): c = not c
    return c


def _block_extent_x(b):
    xs, ok = [], True
    for e in b["ents"]:
        if e["type"] == "LINE":
            for cx in (10, 11):
                v = _g(e, cx)
                if v is not None: xs.append(pd._dec(v, "x"))
        elif e["type"] == "LWPOLYLINE":
            xs += [pd._dec(v, "x") for c, v in e["codes"] if c == 10]
        elif e["type"] == "ARC":
            cx_, r = pd._dec(_g(e, 10, "0"), "cx"), pd._dec(_g(e, 40, "0"), "r")
            a0, a1 = pd._dec(_g(e, 50, "0"), "a0") % 360, pd._dec(_g(e, 51, "0"), "a1") % 360
            if a0 % 90 or a1 % 90: ok = False; continue
            span = (a1 - a0) % 360 or 360
            ang = [a0 + 90 * j for j in range(int(span // 90) + 1)]
            xs += [cx_ + r * {0: 1, 90: 0, 180: -1, 270: 0}[int(a % 360)] for a in ang]
        elif e["type"] not in ("TEXT", "MTEXT", "ATTDEF", "POINT"): ok = False
    return (min(xs), max(xs)) if xs and ok else None


def _walls(lines, tmin, tmax):
    """Parallel LINE pairs with perpendicular distance in [tmin, tmax] and overlapping projections."""
    cand = []
    for i in range(len(lines)):
        for j in range(i + 1, len(lines)):
            (a, b), (c, d) = lines[i]["_p"], lines[j]["_p"]
            ux, uy = b[0] - a[0], b[1] - a[1]
            if ux * (d[1] - c[1]) - uy * (d[0] - c[0]) != 0: continue          # not parallel (exact)
            L2 = ux * ux + uy * uy
            cross = ux * (c[1] - a[1]) - uy * (c[0] - a[0])
            dist, rd = k.sqrt(cross * cross / L2)
            if not tmin <= dist <= tmax: continue
            t = sorted([(c[0] - a[0]) * ux + (c[1] - a[1]) * uy, (d[0] - a[0]) * ux + (d[1] - a[1]) * uy])
            lo, hi = max(F(0), t[0]), min(L2, t[1])
            if hi <= lo: continue
            ov, rd2 = k.sqrt((hi - lo) ** 2 / L2)
            cand.append((dist, i, j, ov, rd or rd2))
    used, walls, amb = {}, [], []
    for dist, i, j, ov, rd in sorted(cand, key=lambda x: (x[0], x[1], x[2])):
        if i in used or j in used:
            if dist in (used.get(i), used.get(j)): amb.append([lines[i]["handle"], lines[j]["handle"]])
            continue
        used[i] = used[j] = dist
        walls.append({"handles": [lines[i]["handle"], lines[j]["handle"]], "layer": lines[i]["layer"], "thickness_du": dist, "length_du": ov, "rounded": rd,
                      "_lines": (lines[i]["_p"], lines[j]["_p"])})
    return walls, amb


def _in_band(pt, w):
    (a, b), (c, d) = w["_lines"]
    ux, uy = b[0] - a[0], b[1] - a[1]
    s1 = ux * (pt[1] - a[1]) - uy * (pt[0] - a[0]); s2 = ux * (pt[1] - c[1]) - uy * (pt[0] - c[0])
    t = (pt[0] - a[0]) * ux + (pt[1] - a[1]) * uy
    return s1 * s2 <= 0 and 0 <= t <= ux * ux + uy * uy


def _room_proposal(op_pt, ext, sx, rot, host, rooms, tol_du):
    """Proposes the room(s) an opening serves, as a VERIFIABLE suggestion (never a decision): a room is proposed when one of
    its outline edges is collinear with one of the host wall's two lines (exactly, or within the declared snap tolerance)
    and the opening's span along the wall overlaps that edge by a positive length. Exact arithmetic; only orthogonal
    rotations are assessed. Returns (rooms, status, evidence)."""
    if host is None or ext is None or op_pt is None: return [], "not_assessed: needs a single host wall and known block geometry", []
    co, si, approx = _cos_sin_deg(rot)
    if approx: return [], "not_assessed: non-orthogonal opening rotation", []
    s0, s1 = sorted([ext[0] * sx, ext[1] * sx])
    span = [(op_pt[0] + co * s0, op_pt[1] + si * s0), (op_pt[0] + co * s1, op_pt[1] + si * s1)]
    found, ev = [], []
    for li, (a, b) in enumerate(host["_lines"]):
        ux, uy = b[0] - a[0], b[1] - a[1]; L2 = ux * ux + uy * uy
        on = lambda q: (ux * (q[1] - a[1]) - uy * (q[0] - a[0])) ** 2 <= tol_du * tol_du * L2
        tpar = lambda q: (q[0] - a[0]) * ux + (q[1] - a[1]) * uy
        o0, o1 = sorted(tpar(q) for q in span)
        for r in rooms:
            if "_P" not in r: continue
            P = r["_P"]
            for ei, (e1, e2) in enumerate(zip(P, P[1:] + P[:1])):
                if not (on(e1) and on(e2)): continue
                t0, t1 = sorted((tpar(e1), tpar(e2)))
                if min(o1, t1) - max(o0, t0) > 0:
                    if r["handle"] not in found: found.append(r["handle"])
                    ev.append({"room": r["handle"], "outline_edge": ei, "wall_line": host["handles"][li]})
    status = {0: "none", 1: "single", 2: "shared"}.get(len(found), "ambiguous")
    return found, status, ev


def compute(req):
    try:
        if not isinstance(req, dict): raise Abstain("invalid_request", "the request must be a JSON object")
        text = req.get("dxf_text")
        if not isinstance(text, str) or not text: raise Abstain("missing_dxf", "dxf_text: the ASCII DXF content", "dxf_text")
        if len(text.encode()) > pd.MAX_BYTES: raise Abstain("too_large", "dxf_text over %d bytes" % pd.MAX_BYTES, "dxf_text")
        hdr, blocks, ents, styles = _read(text)
        ins = hdr.get("$INSUNITS")
        ins = int(ins) if ins not in (None, "") and ins.lstrip("-").isdigit() else None
        unit = pd.METRIC.get(ins)
        layers = {}
        for e in ents:
            layers.setdefault(e["layer"] or "0", {}).setdefault(e["type"], 0); layers[e["layer"] or "0"][e["type"]] += 1
        dims = _dims(ents, unit[1] if unit else None, styles)
        facts = {"file_sha256": hashlib.sha256(text.encode()).hexdigest(), "insunits": ins, "drawing_unit": unit[0] if unit else None,
                 "measurement": hdr.get("$MEASUREMENT"),
                 "header_dimlfac": hdr.get("$DIMLFAC"), "header_dimlfac_note": "default for NEW dimensions only; each dimension uses its style or override",
                 "layers": [{"name": n, "entities": dict(sorted(c.items()))} for n, c in sorted(layers.items())],
                 "blocks": sorted(n for n in blocks if not n.startswith("*")),
                 "dimensions": [{x: v for x, v in d.items() if not x.startswith("_")} for d in dims]}
        unit_checks = {"insunits_metric": unit is not None, "measurement_header_metric": hdr.get("$MEASUREMENT") in (None, "1"),
                       "dimension_text_contradictions": [d["handle"] for d in dims if d.get("text_status") == "text_contradicts_geometry"],
                       "stored_measurement_mismatches": [d["handle"] for d in dims if d.get("measurement_mismatch")],
                       "display_scale_errors": [d["handle"] for d in dims if d.get("display_scale_status") == "display_inconsistent_with_units"]}
        unit_checks["units_consistent"] = (unit_checks["insunits_metric"] and unit_checks["measurement_header_metric"]
                                           and not unit_checks["stored_measurement_mismatches"])
        sugg = {}
        for n in layers:
            hits = [r for r, kws in KEYWORDS.items() if any(kw in n.upper() for kw in kws)]
            if len(hits) == 1: sugg[n] = hits[0]
        res = {"ok": True, "contract": CONTRACT, "contract_version": CONTRACT_VERSION, "status": STATUS, "facts": facts,
               "unit_checks": unit_checks, "suggested_layer_roles": {"roles": sugg, "status": "heuristic_unconfirmed"},
               "measurement_authorized": False, "limitations": LIMITATIONS}
        roles = req.get("layer_roles")
        if roles is None:
            res["requires_confirmation"] = ["layer_roles: confirm or correct the suggested roles to obtain element candidates"]
            res["validation"] = verify(res, text); return res
        if not isinstance(roles, dict) or any(v not in ROLES for v in roles.values()) or any(n not in layers for n in roles):
            raise Abstain("invalid_layer_roles", "layer_roles: {existing layer: %s}" % "|".join(ROLES), "layer_roles")
        if unit is None: raise Abstain("missing_units", "element candidates need a metric $INSUNITS (scale is never assumed)", "dxf_text")
        um = unit[1]
        by = lambda role, typ: [e for e in ents if roles.get(e["layer"]) == role and e["type"] == typ]
        rooms = []
        labels = [(e["handle"], _g(e, 1, ""), _pt(e, 10, 20)) for e in ents if roles.get(e["layer"]) == "label" and e["type"] in ("TEXT", "MTEXT")]
        for e in by("room", "LWPOLYLINE"):
            pts, closed, bulge, extr, paper = pd._lwpoly(e)
            if not closed or bulge or paper or len(pts) < 3:
                rooms.append({"handle": e["handle"], "status": "not_a_simple_closed_outline"}); continue
            P = [(x, y) for x, y in pts]
            if not cm.tl.simple(P): rooms.append({"handle": e["handle"], "status": "self_intersecting"}); continue
            inside = [(h, t) for h, t, p in labels if p and _inside(p, P)]
            edges, rd = cm._edge_lengths([(x * um, y * um) for x, y in P])
            rooms.append({"handle": e["handle"], "layer": e["layer"], "outline_m": [[k.out(x * um), k.out(y * um)] for x, y in P],
                          "area_m2": k.out(abs(cm.tl.area(P)) * um * um), "perimeter_m": k.out(sum(edges)), "rounded": rd,
                          "label": inside[0][1] if len(inside) == 1 else None, "label_handle": inside[0][0] if len(inside) == 1 else None,
                          "label_status": "single" if len(inside) == 1 else ("none" if not inside else "ambiguous"), "_P": P})
        wall_lines = [dict(e, _p=(_pt(e, 10, 20), _pt(e, 11, 21))) for e in by("wall", "LINE")]
        wall_lines = [w for w in wall_lines if w["_p"][0] and w["_p"][1] and w["_p"][0] != w["_p"][1]]
        walls, amb = [], []
        if wall_lines:
            wt = req.get("wall_thickness")
            if not isinstance(wt, dict): raise Abstain("missing_wall_thickness", "wall_thickness {min, max} (with units): the range in which two parallel lines are taken as one wall; no default", "wall_thickness")
            tmin, tmax = k.length(wt.get("min"), "wall_thickness.min", F(1, 1000), F(3)), k.length(wt.get("max"), "wall_thickness.max", F(1, 1000), F(3))
            walls, amb = _walls(wall_lines, tmin / um, tmax / um)
        openings = []
        for e in [x for x in ents if roles.get(x["layer"]) in ("door", "window") and x["type"] == "INSERT"]:
            name, p = _g(e, 2), _pt(e, 10, 20)
            sx = pd._dec(_g(e, 41, "1"), "xscale")
            ext = _block_extent_x(blocks[name]) if name in blocks else None
            host = [w for w in walls if p and _in_band(p, w)]
            snap_in = req.get("snap_tolerance")
            tol_du = (k.length(snap_in, "snap_tolerance", F(0), F(1, 10)) / um) if snap_in is not None else F(0)
            rp, rs, rev = _room_proposal(p, ext, sx, pd._dec(_g(e, 50, "0"), "rotation"), host[0] if len(host) == 1 else None, rooms, tol_du)
            openings.append({"handle": e["handle"], "layer": e["layer"], "role": roles[e["layer"]], "block": name, "insert_m": [k.out(p[0] * um), k.out(p[1] * um)] if p else None,
                             "rotation_deg": _g(e, 50, "0"), "width_m": k.out((ext[1] - ext[0]) * abs(sx) * um) if ext else None,
                             "width_status": "from_block_extent" if ext else "unknown_block_geometry",
                             "host_wall": host[0]["handles"] if len(host) == 1 else None, "host_status": "single" if len(host) == 1 else ("none" if not host else "ambiguous"),
                             "height_m": None, "height_status": "not_in_plan: declare it",
                             "rooms_proposed": rp, "room_proposal_status": rs, "room_proposal_evidence": rev})
        snap = req.get("snap_tolerance")
        links = []
        if snap is not None:
            tol = k.length(snap, "snap_tolerance", F(0), F(1, 10)) / um
            near = lambda a, b: abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol
            for d in [x for x in dims if "_p" in x and roles.get(x["layer"]) == "dimension"]:
                p1, p2 = d["_p"]
                for r in [r for r in rooms if "_P" in r]:
                    if any(near(p1, v) for v in r["_P"]) and any(near(p2, v) for v in r["_P"]):
                        links.append({"dimension": d["handle"], "element": "room", "handle": r["handle"], "measured_m": d["measured_m"], "text_status": d.get("text_status")})
                for w in walls:
                    ends = [pt for ln in w["_lines"] for pt in ln]
                    if any(near(p1, v) for v in ends) and any(near(p2, v) for v in ends):
                        links.append({"dimension": d["handle"], "element": "wall", "handles": w["handles"], "measured_m": d["measured_m"], "text_status": d.get("text_status")})
        res["candidates"] = {
            "status": "heuristic: requires human confirmation",
            "rooms": [{x: v for x, v in r.items() if x != "_P"} for r in rooms],
            "walls": [{"handles": w["handles"], "layer": w["layer"], "thickness_m": k.out(w["thickness_du"] * um), "length_m": k.out(w["length_du"] * um), "rounded": w["rounded"]} for w in walls],
            "ambiguous_wall_lines": amb, "openings": openings, "dimension_links": links}
        res["requires_confirmation"] = ["rooms", "walls", "openings"] + (["dimension text contradictions"] if unit_checks["dimension_text_contradictions"] else []) \
            + (["dimension style scale errors"] if unit_checks["display_scale_errors"] else [])
        res["validation"] = verify(res, text)
        if not res["validation"]["passed"]: raise Abstain("validation_failed", "independent check failed: " + "; ".join(res["validation"]["failures"]))
        return res
    except Abstain as e:
        return dict(cm._abstain(e), contract=CONTRACT, contract_version=CONTRACT_VERSION)


def verify(res, text):
    """Re-read the file independently with plans_dxf.parse (ENTITIES only): entity counts per layer and type must agree;
    room areas re-derived by trapezoids (a different formula from the shoelace)."""
    fails = []
    p = pd.parse(text)
    cnt = {}
    for e in p["entities"]: cnt[(e["layer"] or "0", e["type"])] = cnt.get((e["layer"] or "0", e["type"]), 0) + 1
    mine = {(L["name"], t): n for L in res["facts"]["layers"] for t, n in L["entities"].items()}
    if cnt != mine: fails.append("layer inventory differs from an independent re-read")
    if p["insunits"] != res["facts"]["insunits"]: fails.append("insunits")
    for r in (res.get("candidates") or {}).get("rooms", []):
        if "outline_m" not in r: continue
        P = [(F(x), F(y)) for x, y in r["outline_m"]]
        a = abs(sum((P[(i + 1) % len(P)][0] - P[i][0]) * (P[(i + 1) % len(P)][1] + P[i][1]) for i in range(len(P))) / 2)
        if abs(a - F(r["area_m2"])) > F(1, 10 ** 5): fails.append("room %s area" % r["handle"])
    return {"passed": not fails, "failures": fails, "method": "independent re-read + trapezoid areas"}
