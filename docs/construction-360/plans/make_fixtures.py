"""Generates the SYNTHETIC DXF fixtures with ezdxf (MIT, test/lab only - not a runtime dependency of Aurora).
Not real project drawings. Run: python make_fixtures.py  (writes fixtures/*.dxf)"""
from pathlib import Path
import ezdxf

OUT = Path(__file__).resolve().parent / "fixtures"


def doc(insunits):
    d = ezdxf.new("R2010"); d.header["$INSUNITS"] = insunits; return d


def save(d, name): d.saveas(OUT / name)


d = doc(4)                                                    # millimetres
m = d.modelspace()
m.add_lwpolyline([(1000, 2000), (6000, 2000), (6000, 6000), (1000, 6000)], close=True, dxfattribs={"layer": "A-SALA"})
m.add_lwpolyline([(6000, 2000), (9500, 2000), (9500, 4000), (8000, 4000), (8000, 6000), (6000, 6000)], close=True, dxfattribs={"layer": "A-QUARTO"})
m.add_line((0, 0), (10000, 0), dxfattribs={"layer": "A-PAREDES"})
m.add_text("SALA 20,00 m2", dxfattribs={"layer": "A-TEXTO", "insert": (2000, 3000)})
save(d, "apartment_mm.dxf")

d = doc(0); d.modelspace().add_lwpolyline([(0, 0), (5, 0), (5, 4), (0, 4)], close=True, dxfattribs={"layer": "A-SALA"}); save(d, "no_units.dxf")
d = doc(6); d.modelspace().add_lwpolyline([(0, 0, 0, 0, 0.5), (5, 0), (5, 4), (0, 4)], format="xyseb", close=True, dxfattribs={"layer": "A-SALA"}); save(d, "bulge_m.dxf")
d = doc(6); mm = d.modelspace()
for x in (0, 10): mm.add_lwpolyline([(x, 0), (x + 5, 0), (x + 5, 4), (x, 4)], close=True, dxfattribs={"layer": "A-SALA"})
save(d, "two_candidates_m.dxf")
d = doc(6); b = d.blocks.new("ROOM"); b.add_lwpolyline([(0, 0), (5, 0), (5, 4), (0, 4)], close=True, dxfattribs={"layer": "A-SALA"})
d.modelspace().add_blockref("ROOM", (0, 0), dxfattribs={"layer": "A-SALA"}); save(d, "block_insert_m.dxf")
d = doc(1); d.modelspace().add_lwpolyline([(0, 0), (200, 0), (200, 150), (0, 150)], close=True, dxfattribs={"layer": "A-SALA"}); save(d, "inches.dxf")
print(sorted(p.name for p in OUT.glob("*.dxf")))
