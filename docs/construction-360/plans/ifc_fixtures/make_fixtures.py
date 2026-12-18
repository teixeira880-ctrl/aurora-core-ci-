"""Dev-only generator of IFC fixtures and of their EXTERNAL oracle. Needs IfcOpenShell (LGPL-3.0-or-later, lab venv only;
never imported by the product). The product reader (aurora_unified/plans_ifc.py) is stdlib only and is NOT used here.

Why: the test oracle must not be the parser's author. The .ifc bytes are serialised by IfcOpenShell, and oracle.json is
computed by IfcOpenShell's geometry kernel (OpenCASCADE tessellation; ifcopenshell.util.shape footprint area/perimeter,
volume, z extent, in metres after IfcOpenShell's own unit handling). The entity graph below is written by the executor, so
the oracle is independent of the reader's ARITHMETIC and UNIT logic, not of the scenario choice.

  python make_fixtures.py <out_dir>     -> <name>.ifc + oracle.json
"""
import json, random, sys, uuid
from pathlib import Path

import ifcopenshell
import ifcopenshell.geom
import ifcopenshell.guid
import ifcopenshell.util.shape as shp

_GID = random.Random(20261205)                                  # seeded GlobalIds: regenerating gives the same entity data


def gid(): return ifcopenshell.guid.compress(uuid.UUID(int=_GID.getrandbits(128)).hex)


class B:
    def __init__(self, schema, length="METRE", prefix=None, conversion=None):
        f = self.f = ifcopenshell.file(schema=schema)
        self.schema = schema
        o = f.createIfcCartesianPoint((0.0, 0.0, 0.0))
        self.world = f.createIfcAxis2Placement3D(o, None, None)
        self.ctx = f.createIfcGeometricRepresentationContext(None, "Model", 3, 1.0e-5, self.world, None)
        if conversion:                                              # e.g. foot: an imperial unit the reader must refuse
            m = f.createIfcSIUnit(None, "LENGTHUNIT", None, "METRE")
            dim = f.createIfcDimensionalExponents(1, 0, 0, 0, 0, 0, 0)
            mwu = f.createIfcMeasureWithUnit(f.create_entity("IfcLengthMeasure", 0.3048), m)
            lu = f.createIfcConversionBasedUnit(dim, "LENGTHUNIT", conversion, mwu)
        else:
            lu = f.createIfcSIUnit(None, "LENGTHUNIT", prefix, length)
        au = f.createIfcSIUnit(None, "AREAUNIT", None, "SQUARE_METRE")
        vu = f.createIfcSIUnit(None, "VOLUMEUNIT", None, "CUBIC_METRE")
        self.units = f.createIfcUnitAssignment((lu, au, vu))
        self.project = f.createIfcProject(gid(), None, "Fixture", None, None, None, None, (self.ctx,), self.units)
        site = f.createIfcSite(gid(), None, "Site", None, None, self.place(), None, None, "ELEMENT", None, None, None, None, None)
        bld = f.createIfcBuilding(gid(), None, "Building", None, None, self.place(), None, None, "ELEMENT", None, None, None)
        self.storey = f.createIfcBuildingStorey(gid(), None, "Piso 0", None, None, self.place(), None, None, "ELEMENT", 0.0)
        f.createIfcRelAggregates(gid(), None, None, None, self.project, (site,))
        f.createIfcRelAggregates(gid(), None, None, None, site, (bld,))
        f.createIfcRelAggregates(gid(), None, None, None, bld, (self.storey,))
        self.spaces = []

    def place(self, xyz=(0.0, 0.0, 0.0), axis=None, ref=None):
        f = self.f
        a = f.createIfcAxis2Placement3D(f.createIfcCartesianPoint(xyz), f.createIfcDirection(axis) if axis else None, f.createIfcDirection(ref) if ref else None)
        return f.createIfcLocalPlacement(None, a)

    def rect(self, x, y, pos=(0.0, 0.0), ref=None):
        f = self.f
        p2 = f.createIfcAxis2Placement2D(f.createIfcCartesianPoint(pos), f.createIfcDirection(ref) if ref else None)
        return f.createIfcRectangleProfileDef("AREA", None, p2, x, y)

    def poly(self, pts):
        f = self.f
        cps = [f.createIfcCartesianPoint(p) for p in pts] + []
        cps.append(cps[0])
        return f.createIfcArbitraryClosedProfileDef("AREA", None, f.createIfcPolyline(cps))

    def indexed(self, pts, arc=False):
        f = self.f
        pl = f.createIfcCartesianPointList2D(pts)
        n = len(pts)
        if arc:   # first three points as an arc, then straight back
            segs = [f.create_entity("IfcArcIndex", (1, 2, 3))] + [f.create_entity("IfcLineIndex", (i, i + 1)) for i in range(3, n)] + [f.create_entity("IfcLineIndex", (n, 1))]
        else:
            segs = [f.create_entity("IfcLineIndex", (i, i + 1)) for i in range(1, n)] + [f.create_entity("IfcLineIndex", (n, 1))]
        return f.createIfcArbitraryClosedProfileDef("AREA", None, f.createIfcIndexedPolyCurve(pl, segs, False))

    def space(self, name, profile, depth, direction=(0.0, 0.0, 1.0), placement=None, solid_axis=None, solid_ref=None, quantities=None, mapped=False, voids=None):
        f = self.f
        if voids is not None:
            outer = profile.OuterCurve
            profile = f.createIfcArbitraryProfileDefWithVoids("AREA", None, outer, tuple(v.OuterCurve for v in voids))
        pos = f.createIfcAxis2Placement3D(f.createIfcCartesianPoint((0.0, 0.0, 0.0)), f.createIfcDirection(solid_axis) if solid_axis else None,
                                         f.createIfcDirection(solid_ref) if solid_ref else None)
        solid = f.createIfcExtrudedAreaSolid(profile, pos, f.createIfcDirection(direction), depth)
        item = solid
        if mapped:
            rep0 = f.createIfcShapeRepresentation(self.ctx, "Body", "SweptSolid", (solid,))
            rm = f.createIfcRepresentationMap(self.world, rep0)
            op = f.createIfcCartesianTransformationOperator3D(None, None, f.createIfcCartesianPoint((0.0, 0.0, 0.0)), None, None)
            item = f.createIfcMappedItem(rm, op)
        rep = f.createIfcShapeRepresentation(self.ctx, "Body", "MappedRepresentation" if mapped else "SweptSolid", (item,))
        shape = f.createIfcProductDefinitionShape(None, None, (rep,))
        kw = ["ELEMENT", "INTERNAL" if self.schema == "IFC2X3" else "INTERNAL", None]
        sp = f.createIfcSpace(gid(), None, name, None, None, placement or self.place(), shape, name + " (long)", *kw)
        f.createIfcRelAggregates(gid(), None, None, None, self.storey, (sp,))
        if quantities:
            qs = []
            for qn, kind, val in quantities:
                ent = {"area": "IfcQuantityArea", "length": "IfcQuantityLength", "volume": "IfcQuantityVolume"}[kind]
                qs.append(f.create_entity(ent, qn, None, None, val))
            eq = f.createIfcElementQuantity(gid(), None, "Qto_SpaceBaseQuantities", None, None, qs)
            f.createIfcRelDefinesByProperties(gid(), None, None, None, (sp,), eq)
        self.spaces.append(sp)
        return sp


def oracle(path):
    f = ifcopenshell.open(str(path))
    st = ifcopenshell.geom.settings()
    st.set("use-world-coords", True)
    out = {}
    for sp in f.by_type("IfcSpace"):
        try:
            sh = ifcopenshell.geom.create_shape(st, sp)
            g = sh.geometry
            out[sp.GlobalId] = {"name": sp.Name, "footprint_area_m2": round(shp.get_footprint_area(g), 9),
                                "footprint_perimeter_m": round(shp.get_footprint_perimeter(g), 9),
                                "volume_m3": round(shp.get_volume(g), 9), "z_extent_m": round(shp.get_z(g), 9)}
        except Exception as e:                                  # the kernel itself could not build it
            out[sp.GlobalId] = {"name": sp.Name, "kernel_error": str(e)[:200]}
    return out


def build(out):
    out = Path(out); out.mkdir(parents=True, exist_ok=True)
    cases = {}

    b = B("IFC4")                                               # metres, rectangle, declared quantities that agree
    b.space("Sala", b.rect(4.0, 5.0), 2.7, quantities=[("GrossFloorArea", "area", 20.0), ("NetFloorArea", "area", 19.2), ("Height", "length", 2.7),
                                                       ("GrossPerimeter", "length", 18.0), ("GrossVolume", "volume", 54.0)])
    b.space("Quarto", b.rect(3.2, 3.5, pos=(10.0, 0.0)), 2.6, placement=b.place((20.0, 5.0, 0.0), ref=(0.0, 1.0, 0.0)),
            quantities=[("GrossFloorArea", "area", 13.0)])     # deliberately WRONG declared area (true 11.2) -> must be flagged
    cases["ifc4_metres_rect"] = b

    b = B("IFC4", length="METRE", prefix="MILLI")               # millimetres, L-shaped polyline, rotated placement
    b.space("Cozinha L", b.poly([(0.0, 0.0), (5000.0, 0.0), (5000.0, 2000.0), (2000.0, 2000.0), (2000.0, 4000.0), (0.0, 4000.0)]), 2500.0,
            placement=b.place((1000.0, 1000.0, 3000.0), ref=(0.6, 0.8, 0.0)),
            quantities=[("GrossFloorArea", "area", 14.0), ("Height", "length", 2500.0)])   # Height in mm (project length unit)
    b.space("Corredor idx", b.indexed([(0.0, 0.0), (1200.0, 0.0), (1200.0, 6000.0), (0.0, 6000.0)]), 2400.0)
    cases["ifc4_mm_polyline"] = b

    b = B("IFC2X3", length="METRE", prefix="CENTI")             # IFC2X3, centimetres
    b.space("WC", b.rect(150.0, 220.0), 250.0, quantities=[("GrossFloorArea", "area", 3.3)])
    cases["ifc2x3_cm_rect"] = b

    b = B("IFC4")                                               # every space here must be ABSTAINED, each for its own reason
    b.space("Arco", b.indexed([(0.0, 0.0), (2.0, 1.0), (4.0, 0.0), (4.0, 3.0), (0.0, 3.0)], arc=True), 2.5)
    b.space("Vazio", b.poly([(0.0, 0.0), (6.0, 0.0), (6.0, 6.0), (0.0, 6.0)]), 2.5, voids=[b.poly([(2.0, 2.0), (3.0, 2.0), (3.0, 3.0), (2.0, 3.0)])])
    b.space("Inclinado", b.rect(3.0, 3.0), 2.5, direction=(0.0, 0.6, 0.8))
    b.space("Mapeado", b.rect(3.0, 3.0), 2.5, mapped=True)
    b.space("Eixo rodado", b.rect(3.0, 3.0), 2.5, placement=b.place(axis=(1.0, 0.0, 0.0), ref=(0.0, 0.0, 1.0)))
    cases["ifc4_abstain"] = b

    b = B("IFC4", conversion="FOOT")                            # imperial length unit -> whole file abstains
    b.space("Imperial", b.rect(12.0, 15.0), 9.0)
    cases["ifc4_feet"] = b

    b = B("IFC4")                                               # tilts: the solid's local Z is tipped; only the composition decides
    b.space("Tombado e endireitado", b.rect(4.0, 3.0), 2.5, solid_axis=(1.0, 0.0, 0.0), solid_ref=(0.0, 1.0, 0.0),
            placement=b.place((7.0, 0.0, 0.0), axis=(1.0, 0.0, 0.0), ref=(0.0, 0.0, 1.0)))   # solid Z -> object X -> world Z: READ
    b.space("Tombado", b.rect(4.0, 3.0), 2.5, solid_axis=(1.0, 0.0, 0.0), solid_ref=(0.0, 1.0, 0.0))   # extrudes along world X: ABSTAIN
    b.space("Invertido duas vezes", b.rect(2.0, 5.0), 2.4, solid_axis=(0.0, 0.0, -1.0), solid_ref=(1.0, 0.0, 0.0),
            placement=b.place((0.0, 9.0, 3.0), axis=(0.0, 0.0, -1.0), ref=(0.0, 1.0, 0.0)))  # two flips: extrudes up: READ
    cases["ifc4_tilts"] = b

    b = B("IFC4X3_ADD2")                                        # the third accepted schema, so it is exercised at least once
    b.space("Sala 4x3", b.rect(5.0, 4.0), 2.8, quantities=[("GrossFloorArea", "area", 20.0)])
    b.space("Trapézio", b.indexed([(0.0, 0.0), (6.0, 0.0), (4.0, 3.0), (1.0, 3.0)]), 2.7)
    cases["ifc4x3_metres"] = b

    b = B("IFC4")                                               # paths that decide the output: diagonal edges, clockwise
    b.space("Diagonal horário", b.poly([(0.0, 0.0), (1.0, 3.0), (5.0, 4.0), (6.0, 0.0)]), 2.6)        # clockwise, slanted edges
    sp = b.space("Unidades próprias", b.rect(3.0, 2.0), 2.5)                                        # quantity with its own unit
    f = b.f
    mm2 = f.createIfcSIUnit(None, "AREAUNIT", "MILLI", "SQUARE_METRE")
    cm_ = f.createIfcSIUnit(None, "LENGTHUNIT", "CENTI", "METRE")
    qs = [f.create_entity("IfcQuantityArea", "GrossFloorArea", None, mm2, 6000000.0), f.create_entity("IfcQuantityLength", "Height", None, cm_, 250.0)]
    f.createIfcRelDefinesByProperties(gid(), None, None, None, (sp,), f.createIfcElementQuantity(gid(), None, "Qto_SpaceBaseQuantities", None, None, qs))
    sp = b.space("Conflito", b.rect(4.0, 4.0), 2.5, quantities=[("GrossFloorArea", "area", 16.0)])   # two sets disagree
    f.createIfcRelDefinesByProperties(gid(), None, None, None, (sp,), f.createIfcElementQuantity(
        gid(), None, "Outro_conjunto", None, None, [f.create_entity("IfcQuantityArea", "GrossFloorArea", None, None, 15.0)]))
    sp = b.space("Texto ENDSEC; e ' aspas", b.rect(2.0, 2.0), 2.5)                                  # section keyword inside a string
    sp.Description = "ENDSEC; END-ISO-10303-21; DATA; #999=IFCSPACE('x');"
    cases["ifc4_paths"] = b

    import math, random                                         # differential set: 40 random straight-edged spaces
    rnd = random.Random(20261205)
    b = B("IFC4", length="METRE", prefix="MILLI")
    for i in range(40):
        n = rnd.randint(2, 5); w = [rnd.randint(5, 60) * 100.0 for _ in range(n)]; hgt = [rnd.randint(10, 60) * 100.0 for _ in range(n)]
        top = []                                                # staircase (orthogonal, simple) outline
        for k in range(n - 1, -1, -1):
            top += [(sum(w[:k + 1]), hgt[k]), (sum(w[:k]), hgt[k])]
        poly = [(0.0, 0.0), (sum(w), 0.0)] + top
        poly = [p for j, p in enumerate(poly) if j == 0 or p != poly[j - 1]]
        if i % 3 == 0:
            a = rnd.uniform(0, 2 * math.pi); ref = (math.cos(a), math.sin(a), 0.0)
        else: ref = None
        prof = b.indexed(poly) if i % 2 else b.poly(poly)
        if i % 5 == 0: prof = b.rect(w[0], hgt[0])
        b.space("R%02d" % i, prof, rnd.randint(22, 35) * 100.0, placement=b.place((rnd.uniform(-5e4, 5e4), rnd.uniform(-5e4, 5e4), 0.0), ref=ref))
    cases["ifc4_random40_mm"] = b

    orc = {}
    for name, bb in cases.items():
        p = out / (name + ".ifc")
        bb.f.write(str(p))
        orc[name] = oracle(p)
    (out / "oracle.json").write_text(json.dumps({"generator": "make_fixtures.py", "ifcopenshell": ifcopenshell.version,
                                                 "method": "ifcopenshell.geom (world coords, metres) + ifcopenshell.util.shape",
                                                 "files": orc}, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(orc, indent=1))


if __name__ == "__main__":
    build(sys.argv[1])
