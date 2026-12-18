"""SYNTHETIC plan fixture for the DXF analysis capability (Phase III), written by ezdxf (MIT, test/lab only).
Not a real project drawing. Run: python make_fixtures_p3.py  (writes fixtures/plan_analysis_mm.dxf)
Content (millimetres, $INSUNITS 4):
  A-MURO   walls as parallel LINE pairs: south 0..8000 at y 0/200 (200 mm), partition x 4000/4100 from y 200 to 5800 (100 mm)
  A-AREA   closed room outlines: SALA (200,200)-(4000,5800) 3.8 x 5.6; QUARTO (4100,200)-(7800,5800) 3.7 x 5.6
  A-TEXTO  labels "SALA" and "QUARTO" inside the rooms
  A-PORTA  INSERT of block PORTA (leaf line 0..800 + swing arc) at (1000, 0)
  A-JANELA INSERT of block JANELA (two lines 0..1200) at (5500, 0)
  A-COTA   linear dimensions (style Standard, DIMLFAC 1): SALA width 3800, south wall 8000, QUARTO width 3700 with text
           override "3.90" (contradiction); partition thickness 100 drawn with style EZDXF (DIMLFAC 100, meant for metre
           drawings shown in cm): it DISPLAYS 10000 for 100 mm - a deliberate dimension-style error
"""
from pathlib import Path
import ezdxf

OUT = Path(__file__).resolve().parent / "fixtures"
d = ezdxf.new("R2010", setup=True); d.header["$INSUNITS"] = 4
m = d.modelspace()
for a, b in (((0, 0), (8000, 0)), ((0, 200), (8000, 200)), ((4000, 200), (4000, 5800)), ((4100, 200), (4100, 5800))):
    m.add_line(a, b, dxfattribs={"layer": "A-MURO"})
m.add_lwpolyline([(200, 200), (4000, 200), (4000, 5800), (200, 5800)], close=True, dxfattribs={"layer": "A-AREA"})
m.add_lwpolyline([(4100, 200), (7800, 200), (7800, 5800), (4100, 5800)], close=True, dxfattribs={"layer": "A-AREA"})
m.add_text("SALA", dxfattribs={"layer": "A-TEXTO", "insert": (1500, 3000), "height": 200})
m.add_text("QUARTO", dxfattribs={"layer": "A-TEXTO", "insert": (5500, 3000), "height": 200})
p = d.blocks.new("PORTA"); p.add_line((0, 0), (800, 0)); p.add_arc((0, 0), 800, 0, 90)
j = d.blocks.new("JANELA"); j.add_line((0, 0), (1200, 0)); j.add_line((0, 200), (1200, 200))
m.add_blockref("PORTA", (1000, 0), dxfattribs={"layer": "A-PORTA"})
m.add_blockref("JANELA", (5500, 0), dxfattribs={"layer": "A-JANELA"})
m.add_linear_dim(base=(0, 6500), p1=(200, 5800), p2=(4000, 5800), dimstyle="Standard", dxfattribs={"layer": "A-COTA"}).render()
m.add_linear_dim(base=(0, -800), p1=(0, 0), p2=(8000, 0), dimstyle="Standard", dxfattribs={"layer": "A-COTA"}).render()
m.add_linear_dim(base=(0, 6500), p1=(4100, 5800), p2=(7800, 5800), text="3.90", dimstyle="Standard", dxfattribs={"layer": "A-COTA"}).render()
m.add_linear_dim(base=(0, 3000), p1=(4000, 3000), p2=(4100, 3000), dimstyle="EZDXF", dxfattribs={"layer": "A-COTA"}).render()
d.saveas(OUT / "plan_analysis_mm.dxf")
print("written")

# ---- Phase IV: opening-to-room proposal fixture (plan_openings_mm.dxf), same walls and rooms as above:
#   PORTA rotated 90 at (4000, 2000): span y 2000..2800 on the partition -> serves SALA and QUARTO ("shared")
#   JANELA rotated 45 at (2000, 100): non-orthogonal -> "not_assessed"
#   PORTA at (7900, 100): span x 7900..8700 lies beyond QUARTO's south edge (4100..7800) -> "none"
d = ezdxf.new("R2010", setup=True); d.header["$INSUNITS"] = 4
m = d.modelspace()
for a, b in (((0, 0), (8000, 0)), ((0, 200), (8000, 200)), ((4000, 200), (4000, 5800)), ((4100, 200), (4100, 5800))):
    m.add_line(a, b, dxfattribs={"layer": "A-MURO"})
m.add_lwpolyline([(200, 200), (4000, 200), (4000, 5800), (200, 5800)], close=True, dxfattribs={"layer": "A-AREA"})
m.add_lwpolyline([(4100, 200), (7800, 200), (7800, 5800), (4100, 5800)], close=True, dxfattribs={"layer": "A-AREA"})
m.add_text("SALA", dxfattribs={"layer": "A-TEXTO", "insert": (1500, 3000), "height": 200})
m.add_text("QUARTO", dxfattribs={"layer": "A-TEXTO", "insert": (5500, 3000), "height": 200})
p = d.blocks.new("PORTA"); p.add_line((0, 0), (800, 0)); p.add_arc((0, 0), 800, 0, 90)
j = d.blocks.new("JANELA"); j.add_line((0, 0), (1200, 0)); j.add_line((0, 200), (1200, 200))
m.add_blockref("PORTA", (4000, 2000), dxfattribs={"layer": "A-PORTA", "rotation": 90})
m.add_blockref("JANELA", (2000, 100), dxfattribs={"layer": "A-JANELA", "rotation": 45})
m.add_blockref("PORTA", (7900, 100), dxfattribs={"layer": "A-PORTA"})
d.saveas(OUT / "plan_openings_mm.dxf")
print("written openings fixture")
