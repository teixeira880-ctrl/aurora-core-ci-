"""IFC (STEP Part 21 text) -> measurable spaces (IfcSpace). EXPERIMENTAL, stdlib only, exact Fractions. Not wired to any route.

Gap it closes: engines/ifc (.NET, GeometryGym) only confirms declared records and measures nothing; it cannot run in the
lab container and its library licence is not yet verified (docs/construction-360/plans/IFC_DWG_PDF.md). This reader measures
the simplest exact case and abstains on everything else, space by space, with a reason.

Read (per IfcSpace): the 'Body' representation when it is ONE IfcExtrudedAreaSolid whose profile is an IfcRectangleProfileDef,
or an IfcArbitraryClosedProfileDef bounded by an IfcPolyline or a straight-segment IfcIndexedPolyCurve, extruded vertically,
under vertical placements (rotation about Z only). The outline is returned in the PROFILE's own frame, translated so that its
smallest x and y are 0: rigid motions do not change area, perimeter or volume, and nothing here locates the space on the site.
Quantities are NOT computed here: the outline goes to construction_math.room (the existing room engine) with the extrusion
depth, so floor area, perimeter and volume come from one engine for DXF, IFC and typed input.
Declared quantities (IfcElementQuantity, e.g. Qto_SpaceBaseQuantities) are read with their own units and compared LIKE WITH
LIKE: GrossFloorArea vs profile area, GrossPerimeter vs perimeter, Height vs extrusion depth, GrossVolume vs volume. A
difference beyond TOL_REL is FLAGGED, never corrected; the computed and declared values keep separate provenance.
The extrusion depth is a HEIGHT CANDIDATE only (a space body is not necessarily floor-to-ceiling): it needs confirmation.

Abstains (per space unless stated): no Body representation, several items, IfcMappedItem, boolean/clipped solids, Brep and any
other item, profile with voids, curved segments (IfcArcIndex, trimmed curves), non-vertical extrusion or placement, 3D profile
points, cyclic or broken references. Whole file: no FILE_SCHEMA or a schema whose attribute positions were not verified
(IFC2X3, IFC4, IFC4X3_ADD2 are; positions taken from the EXPRESS schemas via IfcOpenShell at development time, see
tests/test_plans_ifc.py), missing or non-SI length unit (imperial units are not converted), size/entity limits.
"""
import hashlib, re
from fractions import Fraction as F

import construction_math as cm

CONTRACT = "plans.ifc.spaces"
CONTRACT_VERSION = "0.1.0"
STATUS = "EXPERIMENTAL"
Abstain = cm.Abstain
MAX_BYTES = 64 * 1024 * 1024          # untrusted input: real models are large; above this the file is refused, not truncated
MAX_ENTITIES = 1_000_000
MAX_DEPTH = 32                        # nesting of lists in one attribute value
MAX_CHAIN = 64                        # placement chain length (cycle guard)
TOL_REL = F(5, 1000)                  # 0.5 %: declared quantities are exported floats, often rounded by the authoring tool
SCHEMAS = {"IFC2X3", "IFC4", "IFC4X3_ADD2"}
PREFIX = {None: F(1), "MICRO": F(1, 10 ** 6), "MILLI": F(1, 1000), "CENTI": F(1, 100), "DECI": F(1, 10), "KILO": F(1000)}
# attribute positions (0-based), identical in IFC2X3, IFC4 and IFC4X3_ADD2 for every entity used here (verified in the tests)
POS = {"IFCPROJECT.UnitsInContext": 8, "IFCSPACE.Name": 2, "IFCSPACE.ObjectPlacement": 5, "IFCSPACE.Representation": 6,
       "IFCSPACE.LongName": 7, "IFCPRODUCTDEFINITIONSHAPE.Representations": 2, "IFCSHAPEREPRESENTATION.RepresentationIdentifier": 1,
       "IFCSHAPEREPRESENTATION.Items": 3, "IFCEXTRUDEDAREASOLID.SweptArea": 0, "IFCEXTRUDEDAREASOLID.Position": 1,
       "IFCEXTRUDEDAREASOLID.ExtrudedDirection": 2, "IFCEXTRUDEDAREASOLID.Depth": 3, "IFCRECTANGLEPROFILEDEF.ProfileType": 0,
       "IFCRECTANGLEPROFILEDEF.XDim": 3, "IFCRECTANGLEPROFILEDEF.YDim": 4, "IFCARBITRARYCLOSEDPROFILEDEF.ProfileType": 0,
       "IFCARBITRARYCLOSEDPROFILEDEF.OuterCurve": 2, "IFCPOLYLINE.Points": 0, "IFCCARTESIANPOINT.Coordinates": 0,
       "IFCINDEXEDPOLYCURVE.Points": 0, "IFCINDEXEDPOLYCURVE.Segments": 1, "IFCCARTESIANPOINTLIST2D.CoordList": 0,
       "IFCDIRECTION.DirectionRatios": 0, "IFCAXIS2PLACEMENT3D.Axis": 1, "IFCLOCALPLACEMENT.PlacementRelTo": 0,
       "IFCLOCALPLACEMENT.RelativePlacement": 1, "IFCUNITASSIGNMENT.Units": 0, "IFCSIUNIT.UnitType": 1, "IFCSIUNIT.Prefix": 2,
       "IFCSIUNIT.Name": 3, "IFCRELDEFINESBYPROPERTIES.RelatedObjects": 4, "IFCRELDEFINESBYPROPERTIES.RelatingPropertyDefinition": 5,
       "IFCELEMENTQUANTITY.Name": 2, "IFCELEMENTQUANTITY.Quantities": 5, "IFCQUANTITY.Name": 0, "IFCQUANTITY.Unit": 2, "IFCQUANTITY.Value": 3}
MALFORMED = (TypeError, ValueError, IndexError, KeyError, ZeroDivisionError, AttributeError, RecursionError)
QTY = {"IFCQUANTITYAREA": "area", "IFCQUANTITYLENGTH": "length", "IFCQUANTITYVOLUME": "volume"}
COMPARE = [("GrossFloorArea", "area", "floor_area_m2"), ("GrossPerimeter", "length", "perimeter_m"),
           ("Height", "length", "extrusion_depth_m"), ("GrossVolume", "volume", "volume_m3")]
LIMITATIONS = ["IfcSpace only (walls, slabs and openings are not measured here)",
               "one IfcExtrudedAreaSolid per Body; rectangle or straight-edged closed profile; vertical extrusion and placements",
               "outline in the profile's own frame (area/perimeter/volume only; the space is not located on the site)",
               "extrusion depth is a height candidate that needs confirmation; flat top assumed by the room engine",
               "declared quantities are compared, never used to correct; NetFloorArea is read but not compared (it deducts elements)",
               "SI length units only (MICRO/MILLI/CENTI/DECI/KILO METRE); imperial and other conversion-based units abstain"]


# ---------------------------------------------------------------- STEP Part 21 (text) parser
class Ref(int):
    pass


class Enum(str):
    pass


class Typed:
    def __init__(self, name, args): self.name, self.args = name, args


NUM = re.compile(r"[+-]?(?:\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)")
KW = re.compile(r"[A-Z_][A-Z0-9_]*")


def _bad(msg): return Abstain("invalid_ifc", msg, "ifc_text")


def decode(t):
    """ISO 10303-21 string escapes: \\X2\\hhhh...\\X0\\ (UTF-16), \\X4\\...\\X0\\ (UTF-32), \\X\\hh (ISO 8859-1),
    \\S\\c (upper half of the alphabet), \\\\ (backslash). Undecodable sequences are kept as written."""
    if not isinstance(t, str) or "\\" not in t: return t
    def x2(mm, w):
        h = mm.group(1)
        try: return "".join(chr(int(h[i:i + w], 16)) for i in range(0, len(h), w))
        except ValueError: return mm.group(0)
    t = re.sub(r"\\X2\\((?:[0-9A-Fa-f]{4})+)\\X0\\", lambda mm: x2(mm, 4), t)
    t = re.sub(r"\\X4\\((?:[0-9A-Fa-f]{8})+)\\X0\\", lambda mm: x2(mm, 8), t)
    t = re.sub(r"\\X\\([0-9A-Fa-f]{2})", lambda mm: chr(int(mm.group(1), 16)), t)
    t = re.sub(r"\\S\\(.)", lambda mm: chr(ord(mm.group(1)) + 128), t)
    return t.replace("\\\\", "\\")


def _value(s, i, depth):
    """-> (value, next index). Values: None ($), '*', Ref, Enum, str, Fraction, list, Typed."""
    while s[i] in " \t\r\n": i += 1
    c = s[i]
    if c == "$": return None, i + 1
    if c == "*": return "*", i + 1
    if c == "#":
        j = i + 1
        while j < len(s) and s[j].isdigit(): j += 1
        if j == i + 1: raise _bad("bad reference")
        return Ref(int(s[i + 1:j])), j
    if c == "'":
        j, out = i + 1, []
        while True:
            k = s.find("'", j)
            if k < 0: raise _bad("unterminated string")
            out.append(s[j:k])
            if k + 1 < len(s) and s[k + 1] == "'": out.append("'"); j = k + 2; continue
            return "".join(out), k + 1
    if c == ".":
        m = NUM.match(s, i)
        if m and m.end() > i + 1 and s[i + 1].isdigit(): return F(m.group(0)), m.end()
        k = s.find(".", i + 1)
        if k < 0: raise _bad("unterminated enumeration")
        return Enum(s[i + 1:k]), k + 1
    if c == "(":
        if depth >= MAX_DEPTH: raise Abstain("out_of_bounds", "attribute nesting deeper than %d" % MAX_DEPTH, "ifc_text")
        return _list(s, i, depth + 1)
    if c == '"':
        k = s.find('"', i + 1)
        if k < 0: raise _bad("unterminated binary")
        return s[i + 1:k], k + 1
    m = NUM.match(s, i)
    if m and m.end() > i:
        t = m.group(0)
        return F(t + "0" if t.endswith(".") else t), m.end()
    m = KW.match(s, i)
    if m:
        j = m.end()
        while j < len(s) and s[j] in " \t\r\n": j += 1
        if j < len(s) and s[j] == "(":
            args, k = _list(s, j, depth + 1)
            return Typed(m.group(0), args), k
    raise _bad("unexpected character %r" % c)


def _list(s, i, depth):
    assert s[i] == "("
    i += 1; out = []
    while True:
        while s[i] in " \t\r\n": i += 1
        if s[i] == ")": return out, i + 1
        v, i = _value(s, i, depth)
        out.append(v)
        while s[i] in " \t\r\n": i += 1
        if s[i] == ",": i += 1
        elif s[i] != ")": raise _bad("expected ',' or ')'")


def _statements(text):
    """Split the DATA section into statements on ';' outside strings and comments."""
    out, buf, i, n, q = [], [], 0, len(text), False
    start = 0
    while i < n:
        c = text[i]
        if q:
            if c == "'":
                if i + 1 < n and text[i + 1] == "'": i += 2; continue
                q = False
            i += 1; continue
        if c == "'": q = True; i += 1; continue
        if c == "/" and i + 1 < n and text[i + 1] == "*":
            k = text.find("*/", i + 2)
            if k < 0: raise _bad("unterminated comment")
            buf.append(text[start:i]); i = k + 2; start = i; continue
        if c == ";":
            buf.append(text[start:i]); out.append("".join(buf).strip()); buf = []; i += 1; start = i; continue
        i += 1
    if text[start:].strip(): buf.append(text[start:])
    if "".join(buf).strip(): out.append("".join(buf).strip())
    return out


ENT = re.compile(r"#(\d+)\s*=\s*([A-Z_][A-Z0-9_]*)\s*\(", re.S)


class Model:
    def __init__(self, text):
        if "ISO-10303-21" not in text[:200]: raise _bad("not an ISO-10303-21 (STEP) text file")
        sts = _statements(text)                               # string- and comment-aware: ';' or 'ENDSEC' inside a string is text
        try: h0, d0 = sts.index("HEADER"), sts.index("DATA")
        except ValueError: raise _bad("HEADER or DATA section missing")
        m = next((re.match(r"FILE_SCHEMA\s*\(\s*\(\s*'([^']*)'", x) for x in sts[h0:d0] if x.startswith("FILE_SCHEMA")), None)
        if not m: raise _bad("FILE_SCHEMA missing")
        self.schema = m.group(1).strip().upper()
        try: e0 = sts.index("ENDSEC", d0)
        except ValueError: e0 = -1
        if e0 < 0 or "END-ISO-10303-21" not in sts[e0:]: raise _bad("DATA section not terminated (ENDSEC / END-ISO-10303-21 missing): truncated file")
        self.raw, self.types, self._cache = {}, {}, {}
        for st in sts[d0 + 1:e0]:
            if not st: continue
            mm = ENT.match(st)
            if not mm:
                if re.match(r"#\d+\s*=\s*\(", st): self.types[int(st[1:st.index("=")].strip())] = "COMPLEX"; continue
                raise _bad("unreadable statement: %r" % st[:60])
            k = int(mm.group(1))
            if k in self.raw: raise _bad("duplicate entity #%d" % k)
            self.raw[k] = st[mm.end() - 1:]; self.types[k] = mm.group(2)
            if len(self.raw) > MAX_ENTITIES: raise Abstain("out_of_bounds", "more than %d entities" % MAX_ENTITIES, "ifc_text")

    def args(self, k):
        if k not in self._cache:
            if k not in self.raw: raise _bad("reference to missing entity #%d" % k)
            try: v, j = _list(self.raw[k], 0, 0)
            except IndexError: raise _bad("truncated entity #%d" % k)
            if self.raw[k][j:].strip(): raise _bad("trailing text in #%d" % k)
            self._cache[k] = v
        return self._cache[k]

    def type(self, k): return self.types.get(k)

    def get(self, k, what):
        """Attribute by name 'ENTITY.Attr' (positions in POS)."""
        a = self.args(k)
        i = POS[what]
        return a[i] if i < len(a) else None

    def of(self, t): return [k for k, v in self.types.items() if v == t]


# ---------------------------------------------------------------- units
def _si(m, u):
    if not isinstance(u, Ref): return None, "no unit"
    t = m.type(u)
    if t == "IFCSIUNIT":
        p = m.get(u, "IFCSIUNIT.Prefix"); name = m.get(u, "IFCSIUNIT.Name")
        if p is not None and str(p) not in PREFIX: return None, "SI prefix %s not handled" % p
        k = PREFIX[None if p is None else str(p)]
        dim = {"METRE": 1, "SQUARE_METRE": 2, "CUBIC_METRE": 3}.get(str(name))
        if dim is None: return None, "SI unit %s is not a length/area/volume unit" % name
        return (str(m.get(u, "IFCSIUNIT.UnitType")), k ** dim), None
    return None, "%s is not an SI unit (conversion-based or derived units are not converted)" % t


def units(m):
    projs = m.of("IFCPROJECT")
    if len(projs) != 1: raise _bad("expected exactly one IfcProject, found %d" % len(projs))
    ua = m.get(projs[0], "IFCPROJECT.UnitsInContext")
    if not isinstance(ua, Ref) or m.type(ua) != "IFCUNITASSIGNMENT":
        raise Abstain("missing_units", "the project declares no units (IfcUnitAssignment): the drawing scale is unknown", "ifc_text")
    out, notes = {}, []
    for u in m.get(ua, "IFCUNITASSIGNMENT.Units") or []:
        if not isinstance(u, Ref): continue
        t = m.type(u)
        ut = m.get(u, "IFCSIUNIT.UnitType") if t in ("IFCSIUNIT", "IFCCONVERSIONBASEDUNIT") else None
        if str(ut) not in ("LENGTHUNIT", "AREAUNIT", "VOLUMEUNIT"): continue
        val, err = _si(m, u)
        if err: notes.append("%s: %s" % (ut, err)); out[str(ut)] = None
        else: out[str(ut)] = val[1]
    if out.get("LENGTHUNIT") is None:
        why = [n for n in notes if n.startswith("LENGTHUNIT")]
        raise Abstain("unit_unsupported" if why else "missing_units",
                      (why[0] + " - imperial or other non-SI length units are not converted") if why else "no project length unit", "ifc_text")
    return out, notes


# ---------------------------------------------------------------- geometry
def _dir(m, d):
    if not isinstance(d, Ref) or m.type(d) != "IFCDIRECTION": raise Abstain("invalid_geometry", "direction expected")
    r = m.get(d, "IFCDIRECTION.DirectionRatios")
    return [x for x in r]


def _aligned(v):
    """(axis index, sign) if v has exactly one non-zero component, else None."""
    nz = [(i, x) for i, x in enumerate(v) if x != 0]
    return (nz[0][0], 1 if nz[0][1] > 0 else -1) if len(v) == 3 and len(nz) == 1 else None


def _frame_map(m, a2p, v):
    """Image, in the parent frame, of the axis-aligned unit vector v = (index, sign) or 'H' (some horizontal vector),
    under the rotation of IfcAxis2Placement3D a2p. Exact: only frames whose Axis is +-Z (any RefDirection: a rotation
    about Z, possibly flipped) or whose Axis and RefDirection are both axis-aligned (a signed permutation) are handled."""
    if a2p is None: return v
    ax, ref = m.get(a2p, "IFCAXIS2PLACEMENT3D.Axis"), m.args(a2p)[2] if len(m.args(a2p)) > 2 else None
    z = _aligned(_dir(m, ax)) if ax is not None else (2, 1)
    if z is None: raise Abstain("non_vertical_placement", "a placement axis is oblique: the space would not stand vertically")
    x = _aligned(_dir(m, ref)) if ref is not None else ((0, 1) if z[0] == 2 else None)
    if x is not None and x[0] == z[0]: raise Abstain("invalid_geometry", "RefDirection parallel to Axis")
    if v == "H" or v[0] != 2:                                 # a horizontal vector
        if z[0] == 2: return "H" if (v == "H" or x is None) else _perm(z, x, v)
        if v == "H" or x is None: raise Abstain("non_vertical_placement", "a placement tilts the frame: the space would not stand vertically")
        return _perm(z, x, v)
    if z[0] == 2: return (2, z[1] * v[1])                     # local Z through a rotation about Z (or a flip): stays vertical
    return (z[0], z[1] * v[1])                                # local Z mapped onto a horizontal axis


def _perm(z, x, v):
    y = (3 - z[0] - x[0], _cross_sign(z, x))                  # y = z cross x for signed unit axes
    col = {0: x, 1: y, 2: z}[v[0]]
    return (col[0], col[1] * v[1])


def _cross_sign(z, x):
    even = {(0, 1), (1, 2), (2, 0)}                            # e_i x e_j = +e_k when (i, j) is a cyclic pair
    return z[1] * x[1] * (1 if (z[0], x[0]) in even else -1)


def _check_placement(m, p, v=(2, 1)):
    """Follow the placement chain (cycle-guarded) carrying the solid's local Z; returns its world image."""
    seen = set()
    while p is not None:
        if not isinstance(p, Ref): raise Abstain("invalid_geometry", "placement reference expected")
        if p in seen or len(seen) > MAX_CHAIN: raise Abstain("cyclic_reference", "placement chain loops or exceeds %d links" % MAX_CHAIN)
        seen.add(p)
        if m.type(p) != "IFCLOCALPLACEMENT": raise Abstain("unsupported_placement", "%s (only IfcLocalPlacement is handled)" % m.type(p))
        rp = m.get(p, "IFCLOCALPLACEMENT.RelativePlacement")
        if m.type(rp) != "IFCAXIS2PLACEMENT3D": raise Abstain("unsupported_placement", "relative placement %s" % m.type(rp))
        v = _frame_map(m, rp, v)
        p = m.get(p, "IFCLOCALPLACEMENT.PlacementRelTo")
    return v


def _pt2(m, p):
    if m.type(p) != "IFCCARTESIANPOINT": raise Abstain("invalid_geometry", "point expected")
    c = m.get(p, "IFCCARTESIANPOINT.Coordinates")
    if len(c) != 2: raise Abstain("profile_3d", "profile points must be 2D")
    return c


def _profile(m, pr):
    t = m.type(pr)
    if t == "IFCRECTANGLEPROFILEDEF":
        x, y = m.get(pr, "IFCRECTANGLEPROFILEDEF.XDim"), m.get(pr, "IFCRECTANGLEPROFILEDEF.YDim")
        if not (isinstance(x, F) and isinstance(y, F)) or x <= 0 or y <= 0: raise Abstain("invalid_geometry", "rectangle dimensions must be positive")
        return [(-x / 2, -y / 2), (x / 2, -y / 2), (x / 2, y / 2), (-x / 2, y / 2)], "IfcRectangleProfileDef"
    if t == "IFCARBITRARYPROFILEDEFWITHVOIDS": raise Abstain("profile_with_voids", "profile with inner voids (holes): not handled")
    if t != "IFCARBITRARYCLOSEDPROFILEDEF": raise Abstain("unsupported_profile", "profile %s" % t)
    if str(m.get(pr, "IFCARBITRARYCLOSEDPROFILEDEF.ProfileType")) != "AREA": raise Abstain("unsupported_profile", "profile type is not AREA")
    c = m.get(pr, "IFCARBITRARYCLOSEDPROFILEDEF.OuterCurve")
    ct = m.type(c)
    if ct == "IFCPOLYLINE":
        pts = [_pt2(m, p) for p in m.get(c, "IFCPOLYLINE.Points")]
        if len(pts) > 1 and pts[0] == pts[-1]: pts = pts[:-1]
        return [tuple(p) for p in pts], "IfcArbitraryClosedProfileDef/IfcPolyline"
    if ct == "IFCINDEXEDPOLYCURVE":
        pl = m.get(c, "IFCINDEXEDPOLYCURVE.Points")
        if m.type(pl) != "IFCCARTESIANPOINTLIST2D": raise Abstain("profile_3d", "indexed points must be IfcCartesianPointList2D")
        coords = [tuple(p) for p in m.get(pl, "IFCCARTESIANPOINTLIST2D.CoordList")]
        segs = m.get(c, "IFCINDEXEDPOLYCURVE.Segments")
        if segs is None: order = list(range(1, len(coords) + 1))
        else:
            order = []
            for s in segs:
                if not isinstance(s, Typed): raise Abstain("invalid_geometry", "segment must be IfcLineIndex/IfcArcIndex")
                if s.name == "IFCARCINDEX": raise Abstain("arc_segments", "curved (arc) segment in the outline: not handled")
                if s.name != "IFCLINEINDEX": raise Abstain("unsupported_profile", "segment %s" % s.name)
                idx = [int(v) for v in s.args[0]]
                if order and order[-1] != idx[0]: raise Abstain("invalid_geometry", "segments are not contiguous")
                order.extend(idx if not order else idx[1:])
        if any(i < 1 or i > len(coords) for i in order): raise Abstain("invalid_geometry", "segment index out of range")
        pts = [coords[i - 1] for i in order]
        if len(pts) > 1 and pts[0] == pts[-1]: pts = pts[:-1]
        return pts, "IfcArbitraryClosedProfileDef/IfcIndexedPolyCurve"
    if ct in ("IFCTRIMMEDCURVE", "IFCCIRCLE", "IFCELLIPSE", "IFCBSPLINECURVEWITHKNOTS"):
        raise Abstain("arc_segments", "%s outline: curved outlines are not handled" % ct)
    if ct == "IFCCOMPOSITECURVE": raise Abstain("unsupported_profile", "IfcCompositeCurve outline: composite curves are not expanded here (they may be straight)")
    raise Abstain("unsupported_profile", "outer curve %s" % ct)


def _space_geometry(m, sp):
    rep = m.get(sp, "IFCSPACE.Representation")
    if rep is None: raise Abstain("no_body", "the space has no representation")
    reps = [r for r in (m.get(rep, "IFCPRODUCTDEFINITIONSHAPE.Representations") or [])
            if m.type(r) == "IFCSHAPEREPRESENTATION" and m.get(r, "IFCSHAPEREPRESENTATION.RepresentationIdentifier") == "Body"]
    if not reps: raise Abstain("no_body", "no 'Body' shape representation")
    if len(reps) > 1: raise Abstain("ambiguous_body", "several 'Body' representations")
    items = m.get(reps[0], "IFCSHAPEREPRESENTATION.Items") or []
    if len(items) != 1: raise Abstain("several_items", "the Body has %d items (one extruded solid expected)" % len(items))
    it, t = items[0], m.type(items[0])
    if t == "IFCMAPPEDITEM": raise Abstain("mapped_item", "the Body is a mapped (shared) representation: not expanded here")
    if t in ("IFCBOOLEANCLIPPINGRESULT", "IFCBOOLEANRESULT"): raise Abstain("clipped_solid", "boolean/clipped solid (e.g. a sloped ceiling cut): not handled")
    if t != "IFCEXTRUDEDAREASOLID": raise Abstain("unsupported_item", "%s (Brep, tessellated and other bodies are not measured)" % t)
    dv = _dir(m, m.get(it, "IFCEXTRUDEDAREASOLID.ExtrudedDirection"))
    if len(dv) != 3 or dv[0] != 0 or dv[1] != 0 or dv[2] == 0:  # oblique extrusion: the prism is sheared
        raise Abstain("non_vertical_extrusion", "the extrusion direction is not perpendicular to the profile")
    # the profile normal (= extrusion axis, local Z of the solid) must end up vertical in the world, up or down: a flipped
    # frame with a downward extrusion (Revit exports this) is still a vertical prism of the same area and height
    v = _frame_map(m, m.get(it, "IFCEXTRUDEDAREASOLID.Position"), (2, 1))
    v = _check_placement(m, m.get(sp, "IFCSPACE.ObjectPlacement"), v)
    if v == "H" or v[0] != 2: raise Abstain("non_vertical_placement", "the extrusion axis is horizontal in the world: the profile is a vertical section, so no floor outline is available")
    depth = m.get(it, "IFCEXTRUDEDAREASOLID.Depth")
    if not isinstance(depth, F) or depth <= 0: raise Abstain("invalid_geometry", "extrusion depth must be positive")
    pts, kind = _profile(m, m.get(it, "IFCEXTRUDEDAREASOLID.SweptArea"))
    if len(pts) < 3: raise Abstain("invalid_geometry", "fewer than 3 outline points")
    mx, my = min(x for x, _ in pts), min(y for _, y in pts)    # rigid translation to non-negative coordinates (the room
    pts = [(x - mx, y - my) for x, y in pts]                  # engine's number grammar is unsigned); shape unchanged
    return pts, depth, kind, it, m.get(it, "IFCEXTRUDEDAREASOLID.SweptArea")


# ---------------------------------------------------------------- declared quantities
def declared(m, unit_map):
    """-> {space_id: {name: [{"value": Fraction (SI) | None, "kind", "entity", "set"}, ...]}} (every declaration kept)"""
    out = {}
    for rel in m.of("IFCRELDEFINESBYPROPERTIES"):
        eq = m.get(rel, "IFCRELDEFINESBYPROPERTIES.RelatingPropertyDefinition")
        if m.type(eq) != "IFCELEMENTQUANTITY": continue
        qset = m.get(eq, "IFCELEMENTQUANTITY.Name")
        for q in m.get(eq, "IFCELEMENTQUANTITY.Quantities") or []:
            kind = QTY.get(m.type(q))
            if not kind: continue
            name, val, u = m.get(q, "IFCQUANTITY.Name"), m.get(q, "IFCQUANTITY.Value"), m.get(q, "IFCQUANTITY.Unit")
            if not isinstance(val, F): continue
            if u is not None:
                r, err = _si(m, u)
                k = None if err else r[1]
            else:
                k = unit_map.get({"length": "LENGTHUNIT", "area": "AREAUNIT", "volume": "VOLUMEUNIT"}[kind])
            for sp in m.get(rel, "IFCRELDEFINESBYPROPERTIES.RelatedObjects") or []:
                out.setdefault(sp, {}).setdefault(name, []).append({"value": None if k is None else val * k, "raw": str(val), "kind": kind, "entity": "#%d" % q,
                                                                    "set": decode(qset), "unit_known": k is not None})
    return out


# ---------------------------------------------------------------- contract entry point
def _s(x): return cm._out(x)


def compute(req):
    try:
        if not isinstance(req, dict): raise Abstain("invalid_request", "the request must be a JSON object")
        text = req.get("ifc_text")
        if not isinstance(text, str) or not text.strip(): raise Abstain("missing_file", "ifc_text: the IFC (STEP text) content", "ifc_text")
        if len(text.encode("utf-8")) > MAX_BYTES: raise Abstain("out_of_bounds", "IFC larger than %d bytes" % MAX_BYTES, "ifc_text")
        try: m = Model(text)
        except IndexError: raise _bad("truncated statement")
        if m.schema not in SCHEMAS: raise Abstain("schema_unsupported", "FILE_SCHEMA %s: attribute positions verified only for %s" % (m.schema, ", ".join(sorted(SCHEMAS))), "ifc_text")
        umap, unotes = units(m)
        L = umap["LENGTHUNIT"]
        decl = declared(m, umap)
        sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
        spaces, reasons = [], {}
        for sp in sorted(m.of("IFCSPACE")):
            base = {"step_id": "#%d" % sp, "global_id": None, "name": None, "long_name": None}
            try:
                a = m.args(sp)
                base.update(global_id=a[0] if a and isinstance(a[0], str) else None,
                            name=decode(m.get(sp, "IFCSPACE.Name")), long_name=decode(m.get(sp, "IFCSPACE.LongName")))
                pts, depth, kind, solid, prof = _space_geometry(m, sp)
                outline = [[_s(x * L), _s(y * L)] for x, y in pts]
                h = depth * L
                room = cm.room({"floor": {"unit": "m", "outline": outline}, "height": {"value": _s(h), "unit": "m"}})
                if not room.get("ok"): raise Abstain("outline_rejected", "the room engine refused the outline: %s" % room.get("reason"))
                q = room["quantities"]
                computed = {"floor_area_m2": q["floor_area_m2"], "perimeter_m": q["perimeter_m"], "volume_m3": q["volume_m3"], "extrusion_depth_m": _s(h)}
                dq = decl.get(sp, {})
                checks = []
                for qn, kind_q, ck in COMPARE:
                    ds = dq.get(qn)
                    if not ds: checks.append({"quantity": qn, "status": "not_declared"}); continue
                    if len({x["value"] for x in ds}) > 1:              # two quantity sets disagree with each other: flag, do not pick
                        checks.append({"quantity": qn, "status": "DISAGREES", "why": "conflicting declarations",
                                       "declared": [None if x["value"] is None else _s(x["value"]) for x in ds], "declared_entity": [x["entity"] for x in ds]}); continue
                    d = ds[0]
                    if d["kind"] != kind_q or d["value"] is None:
                        checks.append({"quantity": qn, "status": "not_comparable", "why": "unit unknown" if d["value"] is None else "kind %s" % d["kind"]}); continue
                    c = F(computed[ck]); dv = d["value"]
                    rel = abs(c - dv) / abs(dv) if dv else (F(0) if c == 0 else F(1))
                    checks.append({"quantity": qn, "computed": computed[ck], "declared": _s(dv), "declared_entity": d["entity"],
                                   "relative_difference": "%.6f" % float(rel), "status": "agrees" if rel <= TOL_REL else "DISAGREES"})
                spaces.append(dict(base, status="read", floor={"unit": "m", "outline": outline},
                                   height_candidate={"value": _s(h), "unit": "m", "source": "extrusion depth of the space body", "requires_confirmation": True},
                                   computed=computed, computed_by="construction_math.room (engine shared with DXF and typed input)",
                                   declared={k: [{"value": None if v["value"] is None else _s(v["value"]), "raw": v["raw"], "kind": v["kind"], "set": v["set"], "entity": v["entity"]}
                                                 for v in vs] for k, vs in sorted(dq.items())},
                                   checks=checks, flagged=[c["quantity"] for c in checks if c["status"] == "DISAGREES"],
                                   evidence={"profile": kind, "solid": "#%d" % solid, "profile_entity": "#%d" % prof, "raw_outline": [[str(x), str(y)] for x, y in pts], "raw_outline_note": "profile coordinates in the file unit, translated to a 0 minimum",
                                             "length_unit_to_m": str(L), "outline_rounded_to_micrometre": any(F(o) != v * L for row, pt in zip(outline, pts) for o, v in zip(row, pt))},
                                   source={"kind": "plan", "reference": "%s; IfcSpace %s (%s); sha256 %s" % (str(req.get("reference") or "IFC")[:120], base["global_id"], base["step_id"], sha[:16])}))
            except MALFORMED as e:                              # a malformed attribute (wrong type) in this space's graph
                e = Abstain("invalid_ifc", "malformed entity graph for this space: %s" % type(e).__name__)
                ab = cm._abstain(e)
                reasons[ab.get("reason")] = reasons.get(ab.get("reason"), 0) + 1
                spaces.append(dict(base, status="abstained", reason=ab.get("reason"), message=ab.get("message")))
            except Abstain as e:
                ab = cm._abstain(e)
                reasons[ab.get("reason")] = reasons.get(ab.get("reason"), 0) + 1
                spaces.append(dict(base, status="abstained", reason=ab.get("reason"), message=ab.get("message")))
        res = {"ok": True, "contract": CONTRACT, "contract_version": CONTRACT_VERSION, "status": STATUS, "schema": m.schema,
               "units": {k: (None if v is None else str(v)) for k, v in umap.items()}, "unit_notes": unotes,
               "summary": {"spaces": len(spaces), "read": sum(s["status"] == "read" for s in spaces), "abstained": sum(s["status"] == "abstained" for s in spaces),
                           "abstained_by_reason": dict(sorted(reasons.items())), "flagged": sum(bool(s.get("flagged")) for s in spaces)},
               "spaces": spaces, "file_sha256": sha, "entities": len(m.raw), "tolerance_relative": str(TOL_REL),
               "not_read": ["walls, slabs, openings", "space location on the site", "room use beyond Name/LongName"], "limitations": LIMITATIONS}
        v = verify(res, text)
        res["validation"] = v
        if not v["passed"]: raise Abstain("validation_failed", "independent check failed: " + "; ".join(v["failures"][:5]))
        for k, sp_ in enumerate(res["spaces"]):                  # a space the second reading cannot confirm is not reported as read
            why = v["space_failures"].get(sp_["step_id"])
            if why:
                res["spaces"][k] = {kk: sp_[kk] for kk in ("step_id", "global_id", "name", "long_name")}
                res["spaces"][k].update(status="abstained", reason="validation_failed", message=why)
        sm = res["summary"]
        sm["read"] = sum(x["status"] == "read" for x in res["spaces"]); sm["abstained"] = sm["spaces"] - sm["read"]
        sm["abstained_by_reason"] = {}
        for x in res["spaces"]:
            if x["status"] == "abstained": sm["abstained_by_reason"][x["reason"]] = sm["abstained_by_reason"].get(x["reason"], 0) + 1
        sm["abstained_by_reason"] = dict(sorted(sm["abstained_by_reason"].items()))
        sm["flagged"] = sum(bool(x.get("flagged")) for x in res["spaces"])
        return res
    except MALFORMED as e:
        return dict(cm._abstain(Abstain("invalid_ifc", "malformed file: %s" % type(e).__name__, "ifc_text")), contract=CONTRACT, contract_version=CONTRACT_VERSION)
    except Abstain as e:
        return dict(cm._abstain(e), contract=CONTRACT, contract_version=CONTRACT_VERSION)


STR = re.compile(r"'(?:[^']|'')*'")


def _scan(text):
    """Second, independent reading of the file: plain regexes over the text (no tokenizer, no attribute table). String
    literals are first replaced by numbered placeholders, so a ';', 'ENDSEC' or '#9=IFCSPACE(' inside a name is not read
    as structure; the placeholders keep the GlobalId comparable. Comments (/* */) are then removed, so a commented-out entity
    is not counted (a quote inside a comment is not handled: the count then differs and the file abstains, which is fail-safe)."""
    lits = []
    def keep(mm): lits.append(mm.group(0)[1:-1].replace("''", "'")); return "'@%d'" % (len(lits) - 1)
    t2 = re.sub(r"/\*.*?\*/", " ", STR.sub(keep, text), flags=re.S)
    out = {int(k): (t, b) for k, t, b in re.findall(r"#(\d+)\s*=\s*([A-Z0-9_]+)\s*\((.*?)\)\s*;", t2, re.S)}
    return out, lits


NUMS = re.compile(r"[+-]?(?:\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+)")


def _num(t): return F(t + "0" if t.endswith(".") else t)


def _reread_outline(idx, pid):
    t, b = idx[pid]
    if t == "IFCRECTANGLEPROFILEDEF":
        x, y = [_num(v) for v in NUMS.findall(re.sub(r"#\d+", "", b))[-2:]]
        return [(0, 0), (x, 0), (x, y), (0, y)]
    cur = int(re.findall(r"#(\d+)", b)[-1])                    # OuterCurve is the last reference of the profile
    ct, cb = idx[cur]
    if ct == "IFCPOLYLINE":
        pts = [tuple(_num(v) for v in NUMS.findall(idx[int(r)][1])) for r in re.findall(r"#(\d+)", cb)]
    elif ct == "IFCINDEXEDPOLYCURVE":
        refs = re.findall(r"#(\d+)", cb)
        vals = [_num(v) for v in NUMS.findall(idx[int(refs[0])][1])]
        coords = [tuple(vals[k:k + 2]) for k in range(0, len(vals), 2)]
        segs = re.findall(r"IFCLINEINDEX\s*\(\s*\(([^)]*)\)", cb)
        order = []
        for sg in segs:
            ii = [int(v) for v in sg.split(",")]
            order.extend(ii if not order else ii[1:])
        pts = [coords[k - 1] for k in (order or range(1, len(coords) + 1))]
    else: raise ValueError(ct)
    if pts[0] == pts[-1]: pts = pts[:-1]
    return pts


def verify(res, text):
    """Independent checks. File: the number of IFCSPACE statements found by a plain text scan equals the number of spaces
    reported (nothing silently dropped). Per read space: the IfcSpace statement is found by the scan with the same
    GlobalId; the profile numbers are RE-READ from the file text by that separate scan (not from the parsed outline), the
    area is recomputed by its own shoelace x unit^2 and must equal the room engine's area within the micrometre-rounding
    bound. -> {"passed", "failures", "space_failures": {step_id: why}}"""
    fails, per = [], {}
    idx, lits = _scan(text)
    found = {k: b for k, (t, b) in idx.items() if t == "IFCSPACE"}
    if len(found) != res["summary"]["spaces"]: fails.append("text scan finds %d IFCSPACE statements, %d reported" % (len(found), res["summary"]["spaces"]))
    for s in res["spaces"]:
        if s["status"] != "read": continue
        sid = int(s["step_id"][1:])
        g = re.match(r"\s*'@(\d+)'", found.get(sid, ""))
        if not g or lits[int(g.group(1))] != s["global_id"]: per[s["step_id"]] = "IfcSpace statement not found by the text scan"; continue
        try: raw = _reread_outline(idx, int(s["evidence"]["profile_entity"][1:]))
        except (KeyError, ValueError, IndexError, ZeroDivisionError) as e: per[s["step_id"]] = "profile not re-readable by the text scan (%s)" % type(e).__name__; continue
        L = F(s["evidence"]["length_unit_to_m"])
        a2 = sum(raw[i][0] * raw[(i + 1) % len(raw)][1] - raw[(i + 1) % len(raw)][0] * raw[i][1] for i in range(len(raw)))
        area = abs(a2) / 2 * L * L
        # the engine works on the outline rounded to 1 micrometre: each vertex moves <= 0.5e-6 m in x and y, so the area
        # may move by at most about perimeter x 1e-6 m (plus the 1e-6 output rounding)
        tol = F(s["computed"]["perimeter_m"]) * F(1, 10 ** 6) + F(2, 10 ** 6)
        if abs(area - F(s["computed"]["floor_area_m2"])) > tol: per[s["step_id"]] = "area from the re-read profile differs (%s vs %s)" % (_s(area), s["computed"]["floor_area_m2"])
    return {"passed": not fails, "failures": fails, "space_failures": per, "independent_reread": "profile numbers re-read from the file text by a separate regex scan"}


def to_room_request(space, confirmed_height=None, openings=None):
    """Build a construction.room.measurements input from a READ space. The height is the user's CONFIRMED value; the
    extrusion depth is only offered as a candidate and is refused as an implicit default."""
    if space.get("status") != "read": raise Abstain("space_not_read", "this space was abstained: %s" % space.get("reason"))
    if confirmed_height is None:
        raise Abstain("height_not_confirmed", "confirm the room height (candidate from the IFC body: %s m)" % space["height_candidate"]["value"], "height")
    req = {"floor": space["floor"], "height": confirmed_height, "openings": openings or []}
    return req


if __name__ == "__main__":                                      # demo: python plans_ifc.py model.ifc
    import json, sys
    r = compute({"ifc_text": open(sys.argv[1], encoding="utf-8", errors="replace").read(), "reference": sys.argv[1]})
    if not r.get("ok"): print("ABSTAINED:", r.get("reason"), "-", r.get("message")); sys.exit(1)
    print("schema %s, length unit %s m, %s" % (r["schema"], r["units"]["LENGTHUNIT"], json.dumps(r["summary"], ensure_ascii=False)))
    for s in r["spaces"]:
        if s["status"] == "read":
            c = s["computed"]
            print("  %-14s area %10s m2  perimeter %9s m  depth %7s m  volume %10s m3  %s" % (str(s["name"])[:14], c["floor_area_m2"], c["perimeter_m"],
                  c["extrusion_depth_m"], c["volume_m3"], ("FLAGGED " + ",".join(s["flagged"])) if s["flagged"] else ""))
        else:
            print("  %-14s ABSTAINED %s" % (str(s["name"])[:14], s["reason"]))
