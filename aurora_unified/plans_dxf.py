"""DXF (ASCII) -> verifiable room outline for the measurement engines. EXPERIMENTAL, stdlib only, exact Fractions.

What it does: reads the drawing units ($INSUNITS), finds closed LWPOLYLINE entities in MODEL space on the layer the user
SELECTS, and returns construction.room.measurements' "floor" ({"unit": "m", "outline": [...]}) converted exactly from the
file's decimal coordinates, with evidence: file sha256, entity handle, layer, raw vertices, units code, selection.
What it does NOT do (abstains instead): guess the units (missing/0 $INSUNITS), imperial units, arcs (bulges), entities
inside blocks (INSERT), non-default extrusion, paper space, several candidates without a handle, open polylines, DWG/
binary DXF. Layer/handle selection is a MANUAL step and is reported as such ("interpretation": "manual_selection").
Heights, openings and room names are NOT read from the drawing.
"""
import hashlib
from fractions import Fraction as F

import construction_math as cm

CONTRACT = "plans.dxf.room_outline"
CONTRACT_VERSION = "0.1.0"
STATUS = "EXPERIMENTAL"
Abstain = cm.Abstain
MAX_BYTES = 8 * 1024 * 1024
METRIC = {4: ("mm", F(1, 1000)), 5: ("cm", F(1, 100)), 6: ("m", F(1)), 14: ("dm", F(1, 10))}
LIMITATIONS = ["LWPOLYLINE only (no LINE chains, POLYLINE, HATCH, regions)", "straight edges only: bulged (arc) segments abstain",
               "model space, no blocks, default extrusion; the outline is taken as drawn (wall faces vs axes is the user's choice of layer)",
               "height, openings and room names are not read from the drawing"]


def _pairs(text):
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if len(lines) % 2: lines = lines[:-1]
    for i in range(0, len(lines) - 1, 2):
        code = lines[i].strip()
        if not code.lstrip("-").isdigit(): raise Abstain("invalid_dxf", "not an ASCII DXF (group code expected at line %d)" % (i + 1), "dxf_text")
        yield int(code), lines[i + 1].strip()


def _dec(v, what):
    try: return F(v)                                                   # exact from the decimal string in the file
    except (ValueError, ZeroDivisionError): raise Abstain("invalid_dxf", "%s: not a number %r" % (what, v[:20]), "dxf_text")


def parse(text):
    """-> {"insunits": int|None, "entities": [ {type, handle, layer, codes: [(c, v), ...]} ]} (ENTITIES section only)."""
    pairs = list(_pairs(text))
    if not any(c == 0 and v == "SECTION" for c, v in pairs): raise Abstain("invalid_dxf", "no DXF SECTION found: not an ASCII DXF (DWG and binary DXF are not read here)", "dxf_text")
    ins, section, ents, cur, i = None, None, [], None, 0
    while i < len(pairs):
        c, v = pairs[i]
        if c == 0 and v == "SECTION" and i + 1 < len(pairs) and pairs[i + 1][0] == 2:
            section = pairs[i + 1][1]; i += 2; continue
        if c == 0 and v == "ENDSEC":
            if cur: ents.append(cur); cur = None
            section = None; i += 1; continue
        if section == "HEADER" and c == 9 and v == "$INSUNITS" and i + 1 < len(pairs):
            ins = int(pairs[i + 1][1]); i += 2; continue
        if section == "ENTITIES":
            if c == 0:
                if cur: ents.append(cur)
                cur = {"type": v, "handle": None, "layer": None, "codes": []}
            elif cur is not None:
                if c == 5: cur["handle"] = v
                elif c == 8: cur["layer"] = v
                cur["codes"].append((c, v))
        i += 1
    return {"insunits": ins, "entities": ents}


def _lwpoly(e):
    pts, flags, bulge, extr, paper = [], 0, False, [], False
    for c, v in e["codes"]:
        if c == 70: flags = int(v)
        elif c == 10: pts.append([_dec(v, "x"), None])
        elif c == 20:
            if not pts or pts[-1][1] is not None: raise Abstain("invalid_dxf", "vertex y without x", "dxf_text")
            pts[-1][1] = _dec(v, "y")
        elif c == 42 and _dec(v, "bulge") != 0: bulge = True
        elif c in (210, 220, 230): extr.append(_dec(v, "extrusion"))
        elif c == 67 and v.strip() == "1": paper = True
    return pts, bool(flags & 1), bulge, extr, paper


def compute(req):
    try:
        if not isinstance(req, dict): raise Abstain("invalid_request", "the request must be a JSON object")
        text = req.get("dxf_text")
        if not isinstance(text, str) or not text.strip(): raise Abstain("missing_file", "dxf_text: the ASCII DXF content", "dxf_text")
        if len(text.encode("utf-8")) > MAX_BYTES: raise Abstain("out_of_bounds", "DXF larger than %d bytes" % MAX_BYTES, "dxf_text")
        sel = req.get("selection")
        if not isinstance(sel, dict) or not str(sel.get("layer") or "").strip():
            raise Abstain("missing_selection", "selection.layer (and handle if several outlines): which drawn outline is the room? (manual step)", "selection")
        d = parse(text)
        if d["insunits"] in (None, 0): raise Abstain("missing_units", "$INSUNITS absent or 0 (unitless): the drawing scale is unknown - give a dimensioned drawing or the units", "dxf_text")
        if d["insunits"] not in METRIC: raise Abstain("unit_unsupported", "$INSUNITS %d is not a metric unit handled here (mm, cm, dm, m)" % d["insunits"], "dxf_text")
        uname, k = METRIC[d["insunits"]]
        layer = str(sel["layer"])
        on_layer = [e for e in d["entities"] if e["layer"] == layer]
        if any(e["type"] == "INSERT" for e in on_layer):
            raise Abstain("blocks_not_expanded", "layer %r has block references (INSERT): block geometry is not expanded here" % layer, "selection")
        cands = [e for e in on_layer if e["type"] == "LWPOLYLINE"]
        if sel.get("handle"): cands = [e for e in cands if e["handle"] == str(sel["handle"])]
        if not cands: raise Abstain("no_candidate", "no LWPOLYLINE on layer %r%s" % (layer, " with that handle" if sel.get("handle") else ""), "selection")
        if len(cands) > 1: raise Abstain("ambiguous_selection", "several outlines on layer %r (handles %s): choose one" % (layer, ", ".join(str(e["handle"]) for e in cands)), "selection")
        e = cands[0]
        pts, closed, bulge, extr, paper = _lwpoly(e)
        if paper: raise Abstain("paper_space", "the entity is in paper space", "selection")
        if not closed: raise Abstain("open_outline", "the polyline is not closed", "selection")
        if bulge: raise Abstain("arc_segments", "the polyline has arc (bulge) segments: not handled - give a straight-edged outline", "selection")
        if extr and extr != [0, 0, 1]: raise Abstain("non_default_extrusion", "non-default extrusion direction (mirrored/3D entity)", "selection")
        if len(pts) < 3 or any(y is None for _, y in pts): raise Abstain("invalid_dxf", "fewer than 3 complete vertices", "selection")
        outline = [[cm._out(x * k), cm._out(y * k)] for x, y in pts]
        rounded = any(F(o) != v * k for row, (x, y) in zip(outline, pts) for o, v in zip(row, (x, y)))   # beyond 1 micrometre: flagged
        res = {"ok": True, "contract": CONTRACT, "contract_version": CONTRACT_VERSION, "status": STATUS,
               "floor": {"unit": "m", "outline": outline},
               "evidence": {"file_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(), "entity": "LWPOLYLINE", "handle": e["handle"], "layer": layer,
                            "insunits": d["insunits"], "drawing_unit": uname, "scale_to_m": str(k),
                            "raw_vertices": [[str(x), str(y)] for x, y in pts], "interpretation": "manual_selection", "outline_rounded_to_micrometre": rounded,
                            "source_kind": "plan", "reference": str(req.get("reference") or "")[:200]},
               "room_source": {"kind": "plan", "reference": "%s; handle %s; layer %s; sha256 %s" % (str(req.get("reference") or "DXF")[:120], e["handle"], layer, hashlib.sha256(text.encode("utf-8")).hexdigest()[:16])},
               "not_read": ["height", "openings", "room name/use"], "limitations": LIMITATIONS}
        v = verify(res, text)
        res["validation"] = v
        if not v["passed"]: raise Abstain("validation_failed", "independent check failed: " + "; ".join(v["failures"]))
        return res
    except Abstain as e:
        return dict(cm._abstain(e), contract=CONTRACT, contract_version=CONTRACT_VERSION)


def verify(res, text):
    """Re-read the file a second way (line scan for the handle, independent of the section parser), re-convert the raw
    vertices and check: same vertex count and values, outline = raw x scale, simple polygon accepted by the room engine."""
    fails = []
    lines = [l.strip() for l in text.replace("\r\n", "\n").split("\n")]
    h, idx = res["evidence"]["handle"], None
    for i in range(0, len(lines) - 1):
        if lines[i] == "5" and lines[i + 1] == h and i >= 2 and lines[i - 1] == "LWPOLYLINE":
            idx = i; break
    if idx is None: fails.append("handle not found by line scan")
    else:
        xs, ys, j = [], [], idx
        while j + 1 < len(lines) and not (lines[j] == "0" and j > idx):
            if lines[j] == "10": xs.append(lines[j + 1])
            if lines[j] == "20": ys.append(lines[j + 1])
            j += 2
        if [[str(F(x)), str(F(y))] for x, y in zip(xs, ys)] != res["evidence"]["raw_vertices"]: fails.append("vertex re-read differs")
    k = F(res["evidence"]["scale_to_m"])
    if [[cm._out(F(x) * k), cm._out(F(y) * k)] for x, y in res["evidence"]["raw_vertices"]] != res["floor"]["outline"]: fails.append("scale conversion")
    probe = cm.room({"floor": res["floor"], "height": {"value": "1", "unit": "m"}})
    if not probe.get("ok"): fails.append("outline rejected by the room engine: %s" % probe.get("reason"))
    return {"passed": not fails, "failures": fails, "independent_reread": True}
