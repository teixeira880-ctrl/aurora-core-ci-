"""Visual provenance of measurements (Phase IV, EXPERIMENTAL, stdlib only): renders an SVG of a flow-v2 trace in which
every room outline, every opening and every measurement label carries the DXF handles and declared inputs it comes from
(data-* attributes), so a person can see where each number originates. Nothing is computed here: values are copied from
the trace; geometry is drawn from the confirmed element digest. Plan y grows upwards; SVG y grows downwards (flipped).

svg(trace) -> str   (raises ValueError if the trace has no confirmed elements or no room results)"""
from fractions import Fraction as F
from xml.sax.saxutils import escape, quoteattr

SCALE, PAD = 100, 40          # px per metre, margin in px


def svg(trace):
    el, rooms = trace.get("elements"), trace.get("rooms")
    if not el or not rooms: raise ValueError("trace without confirmed elements or room results")
    pts = [(F(x), F(y)) for r in el["rooms"] for x, y in r["outline_m"]] + [(F(o["insert_m"][0]), F(o["insert_m"][1])) for o in el["openings"] if o.get("insert_m")]
    x0, y0 = min(p[0] for p in pts), min(p[1] for p in pts)
    x1, y1 = max(p[0] for p in pts), max(p[1] for p in pts)
    W, H = float((x1 - x0) * SCALE) + 2 * PAD, float((y1 - y0) * SCALE) + 2 * PAD + 30 * (len(rooms) + 2)
    X = lambda x: round(float((F(x) - x0) * SCALE) + PAD, 2)
    Y = lambda y: round(float((y1 - F(y)) * SCALE) + PAD, 2)
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" font-family="sans-serif" font-size="12">' % (W, H, W, H),
           '<title>Origem das medições (EXPERIMENTAL; confirmação humana não é validação profissional)</title>',
           '<desc>%s</desc>' % escape("digest %s; status %s" % (el.get("digest"), trace.get("status")))]
    used = {o["handle"] for r in rooms.values() for o in (r.get("provenance") or {}).get("openings", [])}
    for r in el["rooms"]:
        d = " ".join("%s,%s" % (X(x), Y(y)) for x, y in r["outline_m"])
        measured = r["handle"] in rooms
        out.append('<polygon points="%s" fill="%s" stroke="#333" stroke-width="1.5" data-kind="room-outline" data-handle=%s data-label=%s/>' % (
            d, "#dbe9f6" if measured else "#eeeeee", quoteattr(r["handle"]), quoteattr(r.get("label") or "")))
    for o in el["openings"]:
        if not o.get("insert_m"): continue
        out.append('<circle cx="%s" cy="%s" r="5" fill="%s" data-kind="opening" data-handle=%s data-role=%s data-width-m=%s data-proposal=%s data-rooms-proposed=%s/>' % (
            X(o["insert_m"][0]), Y(o["insert_m"][1]), "#c0392b" if o["handle"] in used else "#999999", quoteattr(o["handle"]), quoteattr(o["role"]),
            quoteattr(str(o.get("width_m"))), quoteattr(str(o.get("room_proposal_status"))), quoteattr(",".join(o.get("rooms_proposed") or []))))
        out.append('<text x="%s" y="%s" data-kind="opening-label" data-handle=%s>%s</text>' % (X(o["insert_m"][0]) + 7, Y(o["insert_m"][1]) - 7, quoteattr(o["handle"]),
                                                                                        escape("%s %s (%s m)" % (o["role"], o["handle"], o.get("width_m")))))
    ty = float((y1 - y0) * SCALE) + 2 * PAD + 10
    for h, r in sorted(rooms.items()):
        pv = r.get("provenance") or {}
        srcs = [h] + [o["handle"] for o in pv.get("openings", [])]
        oc = next(x for x in el["rooms"] if x["handle"] == h)
        cx = sum(F(x) for x, _ in oc["outline_m"]) / len(oc["outline_m"]); cy = sum(F(y) for _, y in oc["outline_m"]) / len(oc["outline_m"])
        out.append('<text x="%s" y="%s" text-anchor="middle" data-kind="room-label" data-handle=%s>%s</text>' % (X(cx), Y(cy), quoteattr(h), escape(r.get("label") or h)))
        for key, val in sorted((r.get("measurements") or {}).items()):
            if not isinstance(val, (str, int)): continue
            ty += 16
            out.append('<text x="%d" y="%s" data-kind="measurement" data-room=%s data-quantity=%s data-sources=%s data-height=%s data-execution=%s>%s</text>' % (
                PAD, round(ty, 2), quoteattr(h), quoteattr(key), quoteattr(",".join(srcs)), quoteattr("%s %s" % (pv.get("room_height", {}).get("value"), pv.get("room_height", {}).get("unit"))),
                quoteattr(str(pv.get("measurement_execution"))),
                escape("%s · %s = %s  ← contorno %s%s; altura declarada %s %s" % (r.get("label") or h, key, val, h,
                       ("; vãos " + ", ".join("%s (%s m × %s %s)" % (o["handle"], o["width_m"], o["height"]["value"], o["height"]["unit"]) for o in pv.get("openings", []))) if pv.get("openings") else "",
                       pv.get("room_height", {}).get("value"), pv.get("room_height", {}).get("unit")))))
    out.append("</svg>")
    return "\n".join(out) + "\n"
