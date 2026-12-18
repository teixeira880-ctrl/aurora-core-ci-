"""plans_ifc (IFC -> measurable IfcSpace) against an EXTERNAL oracle and as untrusted input.
  - fixtures serialised by IfcOpenShell and oracle values from its geometry kernel (docs/construction-360/plans/ifc_fixtures,
    make_fixtures.py, dev-only): every read space matches area, perimeter, volume and height; 40 random spaces included;
  - each abstention has its exact reason; an imperial file abstains as a whole; a wrong declared quantity is FLAGGED;
  - attribute positions used by the reader equal the EXPRESS schemas (frozen extract, IFC2X3 / IFC4 / IFC4X3_ADD2);
  - malformed, truncated, cyclic, deeply nested and randomly mutated files never raise: they abstain;
  - the height is never taken implicitly; the pipeline runs the contract.
Run: python -B -m unittest discover -s aurora_unified/tests -p 'test_plans_ifc.py'"""
import json, random, sys, tempfile, unittest
from fractions import Fraction as F
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "aurora_unified"))
import construction_math as cm  # noqa: E402
import omega_pipeline as op  # noqa: E402
import plans_ifc as pi  # noqa: E402

FIX = ROOT / "docs" / "construction-360" / "plans" / "ifc_fixtures"
TOL = 1e-6                                                     # oracle rounded to 9 decimals; outputs to 6


def load(name): return (FIX / (name + ".ifc")).read_text(encoding="utf-8")


def run(name): return pi.compute({"ifc_text": load(name), "reference": name})


class OracleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.orc = json.loads((FIX / "oracle.json").read_text(encoding="utf-8"))["files"]

    def test_every_read_space_matches_the_external_kernel(self):
        n = 0
        for name in ("ifc4_metres_rect", "ifc4_mm_polyline", "ifc2x3_cm_rect", "ifc4_random40_mm", "ifc4x3_metres", "ifc4_paths"):
            r = run(name)
            self.assertTrue(r["ok"], (name, r))
            self.assertTrue(r["validation"]["passed"], r["validation"])
            for s in r["spaces"]:
                self.assertEqual(s["status"], "read", (name, s))
                o = self.orc[name][s["global_id"]]
                for k, ok in (("floor_area_m2", "footprint_area_m2"), ("perimeter_m", "footprint_perimeter_m"), ("volume_m3", "volume_m3"), ("extrusion_depth_m", "z_extent_m")):
                    self.assertLess(abs(float(s["computed"][k]) - o[ok]), TOL, (name, s["name"], k, s["computed"][k], o[ok]))
                n += 1
        self.assertEqual(n, 51)

    def test_decision_paths_own_units_conflicts_names_and_strings(self):
        r = run("ifc4_paths")
        by = {s["name"]: s for s in r["spaces"]}
        self.assertIn("Diagonal horário", by)                            # \X2\ escapes decoded
        st = lambda s: {c["quantity"]: (c["status"], c.get("declared")) for c in s["checks"] if c["status"] != "not_declared"}
        self.assertEqual(st(by["Unidades próprias"]), {"GrossFloorArea": ("agrees", "6.000000"), "Height": ("agrees", "2.500000")})   # mm2 and cm
        self.assertEqual(st(by["Conflito"]), {"GrossFloorArea": ("DISAGREES", ["16.000000", "15.000000"])})                         # not last-wins
        self.assertEqual(r["summary"]["spaces"], 4)                       # 'ENDSEC;' and '#999=IFCSPACE(' inside strings are text
        self.assertEqual(by["Texto ENDSEC; e ' aspas"]["status"], "read")

    def test_tilts_that_cancel_are_read_and_a_real_tilt_abstains(self):
        """Verticality has no backstop in verify(), so it is pinned here against the kernel: a solid tipped on its side and
        rotated back by its placement, and one flipped twice, are vertical prisms and must match; one only tipped must abstain."""
        r = run("ifc4_tilts"); orc = json.loads((FIX / "oracle.json").read_text(encoding="utf-8"))["files"]["ifc4_tilts"]
        by = {s["name"]: s for s in r["spaces"]}
        self.assertEqual((by["Tombado"]["status"], by["Tombado"]["reason"]), ("abstained", "non_vertical_placement"))
        for n in ("Tombado e endireitado", "Invertido duas vezes"):
            s = by[n]; o = orc[s["global_id"]]; self.assertEqual(s["status"], "read", s)
            for k, ok in (("floor_area_m2", "footprint_area_m2"), ("perimeter_m", "footprint_perimeter_m"), ("volume_m3", "volume_m3"), ("extrusion_depth_m", "z_extent_m")):
                self.assertLess(abs(float(s["computed"][k]) - o[ok]), TOL, (n, k))

    def test_commented_out_space_is_ignored_by_both_readings(self):
        text = load("ifc4_mm_polyline").replace("DATA;", "DATA;\n/* #99999=IFCSPACE('0000000000000000000000',$,'Velho',$,$,$,$,$,.ELEMENT.,.INTERNAL.,$); */", 1)
        r = pi.compute({"ifc_text": text})
        self.assertTrue(r["ok"], r.get("reason")); self.assertTrue(r["validation"]["passed"], r["validation"])
        self.assertEqual(r["summary"]["spaces"], run("ifc4_mm_polyline")["summary"]["spaces"])

    def test_verify_rereads_the_text_and_catches_a_wrong_area(self):
        text = load("ifc4_mm_polyline"); r = run("ifc4_mm_polyline")
        self.assertEqual(pi.verify(r, text)["space_failures"], {})
        r["spaces"][0]["computed"]["floor_area_m2"] = "14.100000"
        self.assertIn(r["spaces"][0]["step_id"], pi.verify(r, text)["space_failures"])
        r["summary"]["spaces"] += 1
        self.assertFalse(pi.verify(r, text)["passed"])                    # a silently dropped space fails the file


class RealFileTest(unittest.TestCase):
    """A real third-party export (Autodesk Revit 2011, IFC2X3; CC BY 4.0, BSI (2020) 'Duplex Apartment Test Files',
    buildingSMART International; see ifc_fixtures/real/README.md). Oracle: IfcOpenShell's kernel."""
    def test_duplex_read_rate_reasons_and_values(self):
        d = FIX / "real"
        orc = json.loads((d / "real_oracle.json").read_text(encoding="utf-8"))["files"]["Duplex_A_20110907.ifc"]
        r = pi.compute({"ifc_text": (d / "Duplex_A_20110907.ifc").read_text(encoding="utf-8", errors="replace")})
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["file_sha256"], orc["sha256"])
        self.assertEqual((r["summary"]["spaces"], r["summary"]["read"]), (21, 17))
        self.assertEqual(r["summary"]["abstained_by_reason"], {"non_vertical_placement": 2, "unsupported_item": 2})
        self.assertNotIn("invalid_ifc", r["summary"]["abstained_by_reason"])   # on a valid real file that would be a reader bug
        for s in r["spaces"]:
            if s["status"] != "read": continue
            o = orc["spaces"][s["global_id"]]
            for k, ok in (("floor_area_m2", "footprint_area_m2"), ("perimeter_m", "footprint_perimeter_m"), ("volume_m3", "volume_m3"), ("extrusion_depth_m", "z_extent_m")):
                self.assertLess(abs(float(s["computed"][k]) - o[ok]), 1e-5, (s["name"], k))

    def test_external_real_files_when_present(self):
        """Clinic (13 MB), Duplex_M (8.8 MB) and an IFC4 Revit 2020 export (2.9 MB) are not committed (size). Download them into
        a folder (sources and sha256 in real/external_oracle.json) and set AURORA_IFC_REAL_DIR to run this regression."""
        import hashlib, os
        d = os.environ.get("AURORA_IFC_REAL_DIR")
        if not d: self.skipTest("AURORA_IFC_REAL_DIR not set: external real IFC files not checked")
        ext = json.loads((FIX / "real" / "external_oracle.json").read_text(encoding="utf-8"))["files"]
        found = 0
        for name, orc in ext.items():
            p = Path(d) / name
            if not p.exists(): continue
            found += 1
            r = pi.compute({"ifc_text": p.read_text(encoding="utf-8", errors="replace")})
            self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(), orc["sha256"], name)   # file bytes; the reader hashes the text it gets
            self.assertEqual(r["summary"], orc["reader_baseline_summary"], name)
            for s in r["spaces"]:
                if s["status"] != "read": continue
                o = orc["spaces"][s["global_id"]]
                for k, ok in (("floor_area_m2", "footprint_area_m2"), ("perimeter_m", "footprint_perimeter_m"), ("volume_m3", "volume_m3"), ("extrusion_depth_m", "z_extent_m")):
                    self.assertLess(abs(float(s["computed"][k]) - o[ok]), 1e-4, (name, s["name"], k))
                if name == "gym.ifc":                      # the export's declared GrossPerimeter is ~300x too small: flagged, not corrected
                    self.assertEqual(s["flagged"], ["GrossPerimeter"], s["name"])
        self.assertGreater(found, 0, "AURORA_IFC_REAL_DIR set but none of the external files is there")

    def test_abstentions_have_their_exact_reason(self):
        r = run("ifc4_abstain")
        got = {s["name"]: s["reason"] for s in r["spaces"]}
        self.assertEqual(got, {"Arco": "arc_segments", "Vazio": "profile_with_voids", "Inclinado": "non_vertical_extrusion",
                               "Mapeado": "mapped_item", "Eixo rodado": "non_vertical_placement"})
        self.assertEqual(r["summary"]["read"], 0)
        for s in r["spaces"]: self.assertNotIn("computed", s)          # nothing measured for an abstained space

    def test_imperial_units_abstain_for_the_whole_file(self):
        r = run("ifc4_feet")
        self.assertFalse(r["ok"]); self.assertEqual(r["reason"], "unit_unsupported")

    def test_declared_quantities_compared_like_with_like_and_flagged_never_corrected(self):
        r = run("ifc4_metres_rect")
        sala, quarto = (next(s for s in r["spaces"] if s["name"] == n) for n in ("Sala", "Quarto"))
        self.assertEqual({c["quantity"]: c["status"] for c in sala["checks"]},
                         {"GrossFloorArea": "agrees", "GrossPerimeter": "agrees", "Height": "agrees", "GrossVolume": "agrees"})
        self.assertEqual(quarto["flagged"], ["GrossFloorArea"])
        self.assertEqual(quarto["computed"]["floor_area_m2"], "11.200000")      # the geometry, not the declared 13
        self.assertEqual(quarto["declared"]["GrossFloorArea"][0]["value"], "13.000000")
        self.assertEqual(r["summary"]["flagged"], 1)
        cozinha = next(s for s in run("ifc4_mm_polyline")["spaces"] if s["name"] == "Cozinha L")
        h = next(c for c in cozinha["checks"] if c["quantity"] == "Height")    # declared 2500 in the project unit (mm)
        self.assertEqual((h["declared"], h["status"]), ("2.500000", "agrees"))


class SchemaPositionsTest(unittest.TestCase):
    def test_positions_equal_the_express_schemas(self):
        ex = json.loads((FIX / "ifc_schema_attributes.json").read_text(encoding="utf-8"))["schemas"]
        self.assertEqual(set(ex), pi.SCHEMAS)
        alias = {"IFCQUANTITY": ("IfcQuantityArea", "IfcQuantityLength", "IfcQuantityVolume")}
        val = {"IfcQuantityArea": "AreaValue", "IfcQuantityLength": "LengthValue", "IfcQuantityVolume": "VolumeValue"}
        checked = 0
        for key, i in pi.POS.items():
            ent, attr = key.split(".")
            names = alias.get(ent) or [n for n in ex["IFC4"] if n.upper() == ent]
            self.assertTrue(names, key)
            for sch in pi.SCHEMAS:
                for n in names:
                    if n not in ex[sch]: continue                       # IfcIndexedPolyCurve does not exist in IFC2X3
                    want = val[n] if attr == "Value" else attr
                    self.assertEqual(ex[sch][n][i], want, (sch, n, i)); checked += 1
        self.assertGreater(checked, 90)


class UntrustedInputTest(unittest.TestCase):
    def _abstains(self, text, reason=None):
        r = pi.compute({"ifc_text": text})
        self.assertIsInstance(r, dict)
        if reason: self.assertEqual((r.get("ok"), r.get("reason")), (False, reason), r)
        return r

    def test_malformed_files(self):
        good = load("ifc4_metres_rect")
        self._abstains("hello", "invalid_ifc")
        self._abstains(good[: len(good) // 2], "invalid_ifc")
        self._abstains(good.replace("FILE_SCHEMA(('IFC4'))", "FILE_SCHEMA(('IFC5'))"), "schema_unsupported")
        self._abstains(good.replace("IFCUNITASSIGNMENT(", "IFCUNITASSIGNMENTX("), "missing_units")
        dup = good.replace("DATA;\n", "DATA;\n#1=IFCCARTESIANPOINT((0.,0.,0.));\n#1=IFCCARTESIANPOINT((0.,0.,0.));\n", 1)
        self._abstains(dup, "invalid_ifc")
        deep = good.replace("DATA;\n", "DATA;\n#999999=IFCCARTESIANPOINT(" + "(" * 40 + "0." + ")" * 40 + ");\n", 1)
        r = self._abstains(deep)
        self.assertTrue(r["ok"])                                 # an unreferenced deep entity is never parsed (lazy)
        with self.assertRaises(cm.Abstain): pi._value("(" * 40 + "1" + ")" * 40, 0, 0)

    def test_cyclic_placement_abstains_for_that_space(self):
        good = load("ifc4_metres_rect")
        lines = good.split("\n")
        lp = [l for l in lines if "=IFCLOCALPLACEMENT(" in l]
        sp = [l for l in lines if "=IFCSPACE(" in l][0]
        pl_id = sp.split(",")[5]                                 # the space's ObjectPlacement reference
        line = next(l for l in lp if l.startswith(pl_id + "="))
        cyc = good.replace(line, line.replace("IFCLOCALPLACEMENT($,", "IFCLOCALPLACEMENT(%s," % pl_id))
        r = pi.compute({"ifc_text": cyc})
        self.assertTrue(r["ok"])
        self.assertEqual([s["reason"] for s in r["spaces"] if s["status"] == "abstained"], ["cyclic_reference"])

    def test_random_mutations_never_raise(self):
        base = load("ifc4_mm_polyline"); rnd = random.Random(5)
        alphabet = "#$*().,;'=0123456789ABCDEFXYZ \n"
        for _ in range(300):
            t = list(base)
            for _ in range(rnd.randint(1, 6)):
                k = rnd.randrange(len(t))
                op_ = rnd.random()
                if op_ < 0.4: t[k] = rnd.choice(alphabet)
                elif op_ < 0.7: del t[k]
                else: t.insert(k, rnd.choice(alphabet))
            r = pi.compute({"ifc_text": "".join(t)})            # must return, never raise
            self.assertIn("ok", r)
            if r["ok"]:
                for s in r["spaces"]:
                    if s["status"] == "read": self.assertTrue(cm.room({"floor": s["floor"], "height": {"value": "2.5", "unit": "m"}})["ok"])

    def test_size_limit(self):
        self._abstains("ISO-10303-21;" + " " * (pi.MAX_BYTES + 1), "out_of_bounds")


class FlowTest(unittest.TestCase):
    def test_height_is_confirmed_never_implicit(self):
        s = next(s for s in run("ifc4_metres_rect")["spaces"] if s["name"] == "Sala")
        self.assertTrue(s["height_candidate"]["requires_confirmation"])
        with self.assertRaises(cm.Abstain): pi.to_room_request(s)
        req = pi.to_room_request(s, {"value": "2.6", "unit": "m"},
                                 [{"id": "P1", "kind": "door", "width": {"value": "0.8", "unit": "m"}, "height": {"value": "2", "unit": "m"}, "count": 1}])
        r = cm.room(req)
        self.assertTrue(r["ok"], r)
        self.assertEqual((r["quantities"]["floor_area_m2"], r["quantities"]["walls_net_m2"]), ("20.000000", "45.200000"))

    def test_pipeline_runs_the_contract(self):
        key = {"id": "ifc-test", "scopes": ["calc"], "models": [], "engines": [], "daily_requests": 0}
        r = op.run({"source": "eval", "capability": "plans.ifc.spaces", "input": {"ifc_text": load("ifc2x3_cm_rect")}},
                   key, "e0a1b2c3d4e5", op.Ledger(tempfile.mkdtemp(prefix="ifc-")), licences={})
        self.assertEqual(r["result_class"], "exploratory", r)
        self.assertEqual(r["result"]["summary"]["read"], 1)


if __name__ == "__main__":
    unittest.main()
