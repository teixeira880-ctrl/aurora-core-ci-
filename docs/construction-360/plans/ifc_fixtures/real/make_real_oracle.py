"""Dev-only: oracle values for REAL third-party IFC files from IfcOpenShell's geometry kernel (LGPL, lab venv only).
  python make_real_oracle.py <file.ifc> [...] > real_oracle.json"""
import json, sys, hashlib
from pathlib import Path
import ifcopenshell, ifcopenshell.geom, ifcopenshell.util.shape as shp

out = {"method": "ifcopenshell.geom (world coords, metres) + ifcopenshell.util.shape", "ifcopenshell": ifcopenshell.version, "files": {}}
st = ifcopenshell.geom.settings(); st.set("use-world-coords", True)
for p in sys.argv[1:]:
    m = ifcopenshell.open(p); rows = {}
    for sp in m.by_type("IfcSpace"):
        try:
            g = ifcopenshell.geom.create_shape(st, sp).geometry
            rows[sp.GlobalId] = {"name": sp.Name, "footprint_area_m2": round(shp.get_footprint_area(g), 9), "footprint_perimeter_m": round(shp.get_footprint_perimeter(g), 9),
                                 "volume_m3": round(shp.get_volume(g), 9), "z_extent_m": round(shp.get_z(g), 9)}
        except Exception as e:
            rows[sp.GlobalId] = {"name": sp.Name, "kernel_error": str(e)[:200]}
    out["files"][Path(p).name] = {"sha256": hashlib.sha256(Path(p).read_bytes()).hexdigest(), "spaces": rows}
print(json.dumps(out, indent=1, ensure_ascii=False))
