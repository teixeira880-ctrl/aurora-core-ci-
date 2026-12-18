"""Ceramic tiling: CUT LIST and VISUAL LAYOUT of the layout chosen by tiling_layout.compute (gen 2, unchanged).
EXPERIMENTAL, not part of the API (only via the flag-gated pipeline), stdlib only, no I/O. Exact Fractions inside; decimals (6 places, metres) outside.

export(req) -> {"ok": True, "layout": <compute() result>, "pieces": [...], "cut_list": [...], "svg": "<svg ...>"}
             or the same abstention compute() returns (nothing is drawn or listed from an unverified layout).

Every piece of the chosen alternative, in grid order (row, col), with:
  kind        full | cut_straight (one straight cut: dimensions given) | cut_shaped (any other cut)
  tile        the tile rectangle as laid [x0, y0, x1, y1] (metres, surface coordinates)
  laid_area   area actually covered (holes removed)
  cut         for cut_straight: {"keep": [w, h], "axis": x|y}; for cut_shaped: the laid outline (surface n tile) and,
              when an opening/obstacle crosses the tile, "hole_ids" - the hole notch itself is NOT drawn as a cut path
              (the outline given is before the notch): marked "needs_manual_marking": true. No shape is invented.
  sliver      true when the smallest side is below options.min_cut
Traceability: the result carries the contract version and the chosen alternative; piece ids are "r<row>c<col>" of the
same grid compute() verified, so a cut list line can be found on the drawing and re-derived from the same input.
"""
from fractions import Fraction as F

import tiling_layout as tl

VERSION = "0.1.0"
SVG_MAX_PIECES = 5000


def _d(f): return tl.g1._s(tl._dec(f))


def _pieces(p, chosen):
    out = []
    for r, c, t, wh in tl._grid(p, chosen["pattern"], chosen["orientation"], chosen["origin"]):
        info = tl._piece(p, t)
        if not info: continue
        x0, y0, x1, y1 = tl.bbox(t)
        rec = {"id": "r%dc%d" % (r, c), "row": r, "col": c, "tile": [_d(x0), _d(y0), _d(x1), _d(y1)], "laid_area_m2": _d(info["area"])}
        if info["full"]: rec["kind"] = "full"
        elif info.get("straight"):
            rec["kind"] = "cut_straight"; rec["cut"] = {"keep_m": [_d(info["dims"][0]), _d(info["dims"][1])], "axis": info["cut_axis"]}
        else:
            region = tl.clip(p["surface"], t)
            hids = [hid for hid, hp in p["holes"] if tl.area(tl.clip(t, hp)) > 0]
            rec["kind"] = "cut_shaped"
            rec["cut"] = {"outline_m": [[_d(x), _d(y)] for x, y in region], "hole_ids": hids, "needs_manual_marking": bool(hids)}
        mc = p["opt"]["min_cut"]
        rec["sliver"] = bool(mc is not None and not info["full"] and info.get("min_side", 0) < mc)
        rec["_poly"] = tl.clip(p["surface"], t)
        out.append(rec)
    return out


def _svg(p, pieces):
    x0, y0, x1, y1 = tl.bbox(p["surface"])
    w, h = x1 - x0, y1 - y0
    s = F(800) / max(w, h)                                   # 800 px on the long side; y flipped (plan view)
    pt = lambda x, y: "%.2f,%.2f" % (float((x - x0) * s) + 10, float((y1 - y) * s) + 10)
    poly = lambda pts, style: '<polygon points="%s" %s/>' % (" ".join(pt(x, y) for x, y in pts), style)
    W, H = float(w * s) + 20, float(h * s) + 20
    el = ['<svg xmlns="http://www.w3.org/2000/svg" width="%.0f" height="%.0f" viewBox="0 0 %.0f %.0f">' % (W, H, W, H),
          '<title>Aurora - implantação cerâmica (EXPERIMENTAL, não é desenho de execução)</title>']
    fill = {"full": "#dfe7ef", "cut_straight": "#f3d9a4", "cut_shaped": "#f0b8a8"}
    for pc in pieces:
        style = 'fill="%s" stroke="#556" stroke-width="0.6"' % ("#e06666" if pc["sliver"] else fill[pc["kind"]])
        el.append(poly(pc["_poly"], style + ' data-id="%s"' % pc["id"]))
    for hid, hp in p["holes"]:
        el.append(poly(hp, 'fill="#ffffff" stroke="#222" stroke-width="1.2" stroke-dasharray="4 2" data-hole="%s"' % hid))
    el.append(poly(p["surface"], 'fill="none" stroke="#111" stroke-width="2"'))
    el.append("</svg>")
    return "\n".join(el)


def export(req):
    res = tl.compute(req)
    if not res.get("ok"): return res
    p = tl.parse(req)
    ch = res["chosen"]
    pieces = _pieces(p, ch)
    n_cut = sum(1 for x in pieces if x["kind"] != "full")
    if len(pieces) != res["quantities"]["layout_pieces"] or n_cut != ch["cut"]:     # same grid as the verified layout, or nothing
        return {"ok": False, "reason": "export_mismatch", "message": "piece list does not match the verified layout (%d/%d)" % (len(pieces), res["quantities"]["layout_pieces"]),
                "contract": tl.CONTRACT, "contract_version": tl.CONTRACT_VERSION}
    svg = _svg(p, pieces) if len(pieces) <= SVG_MAX_PIECES else None
    for x in pieces: x.pop("_poly")
    cut_list = [{"id": x["id"], "kind": x["kind"], **x["cut"], "sliver": x["sliver"]} for x in pieces if x["kind"] != "full"]
    return {"ok": True, "export_version": VERSION, "contract": tl.CONTRACT, "contract_version": tl.CONTRACT_VERSION, "status": tl.STATUS,
            "chosen": {k: ch[k] for k in ("pattern", "orientation", "origin")}, "layout": res,
            "counts": {"pieces": len(pieces), "full": len(pieces) - n_cut, "cut_straight": sum(1 for x in pieces if x["kind"] == "cut_straight"),
                       "cut_shaped": sum(1 for x in pieces if x["kind"] == "cut_shaped"),
                       "needs_manual_marking": sum(1 for x in cut_list if x.get("needs_manual_marking")), "slivers": sum(1 for x in pieces if x["sliver"])},
            "pieces": pieces, "cut_list": cut_list, "svg": svg,
            "svg_note": None if svg else "more than %d pieces: drawing omitted" % SVG_MAX_PIECES,
            "limitations": tl.LIMITATIONS + ["the cut list is geometric: no cutting order, no tool path; hole notches are flagged for manual marking, not drawn"]}
