"""Phase III engines: earthworks, formwork, rebar schedule, networks, openings schedule, consumption sheet coverage.
Hand-derived oracle values (derivations in comments); every technical factor is declared in the request. Offline.
Run: python -B -m unittest discover -s tests -p 'test_omega_p3_engines.py'"""
import sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import p2_env  # noqa: F401
import earthworks, formwork, rebar, networks, openings_schedule as osch, consumption
import omega_pipeline as op
import capability_catalog as cc
import aua_defs

L = lambda v, u="m": {"value": v, "unit": u}
DOC = {"kind": "document", "reference": "fixture"}
DS = {"kind": "manufacturer_datasheet", "reference": "FT fixture"}
D = lambda v, u=None: dict({"value": v, "source": DOC}, **({"unit": u} if u else {}))


def ab(t, r, reason): t.assertFalse(r["ok"], r); t.assertEqual(r["reason"], reason, r.get("message"))


PIT = {"id": "p", "kind": "pit", "use": "excavation", "length": L("10"), "width": L("6"), "depth": L("2"), "working_space": L("0.5"),
       "sides": {"slope_h_per_v": D("1")}, "source": DOC}


class Earthworks(unittest.TestCase):
    def test_pit_trench_sections_and_factors(self):
        r = earthworks.compute({"items": [PIT,
            {"id": "t", "kind": "trench", "use": "excavation", "length": L("20"), "width": L("0.6"), "depth": L("1"), "working_space": L("0"), "sides": {"vertical": True}},
            {"id": "s", "kind": "sections", "use": "fill", "method": "prismoidal", "sections": [{"chainage": "0", "area_m2": "2"}, {"chainage": "10", "area_m2": "4"}, {"chainage": "20", "area_m2": "3"}]}],
            "factors": {"swell_pct": D("25"), "bank_per_compacted": D("1.1"), "reuse_fraction": D("0.5")}})
        self.assertTrue(r["ok"], r)
        v = {i["id"]: i["volume_m3"] for i in r["items"]}
        # pit: a 11, b 7, s 1, d 2 -> 2/6 (77 + 4 x 13 x 9 + 15 x 11) = 710/3; trench 20 x 0.6 x 1 = 12; Simpson 10/3 (2 + 16 + 3) = 70
        self.assertEqual((v["p"], v["t"], v["s"]), ("236.666667", "12.000000", "70.000000"))
        t = r["totals"]   # loose 2238/9 x 1.25; fill need 70 x 1.1 = 77; reuse min(124.33, 77) = 77
        self.assertEqual((t["excavation_loose_m3"], t["fill_bank_needed_m3"], t["import_bank_m3"], t["surplus_bank_m3"]), ("310.833333", "77.000000", "0.000000", "171.666667"))

    def test_average_end_area_and_missing_factors_are_reported_not_assumed(self):
        r = earthworks.compute({"items": [{"id": "s", "kind": "sections", "use": "excavation", "method": "average_end_area",
                                           "sections": [{"chainage": "0", "area_m2": "2"}, {"chainage": "10", "area_m2": "4"}, {"chainage": "25", "area_m2": "0"}]}]})
        self.assertEqual(r["totals"]["excavation_bank_m3"], "60.000000")       # 10 x 3 + 15 x 2
        self.assertNotIn("excavation_loose_m3", r["totals"]); self.assertTrue(r["not_computed"])

    def test_refusals(self):
        p = dict(PIT); p.pop("sides"); ab(self, earthworks.compute({"items": [p]}), "missing_sides")
        p = dict(PIT); p.pop("working_space"); ab(self, earthworks.compute({"items": [p]}), "missing_working_space")
        s = {"id": "s", "kind": "sections", "use": "fill", "method": "prismoidal", "sections": [{"chainage": "0", "area_m2": "2"}, {"chainage": "10", "area_m2": "4"}]}
        ab(self, earthworks.compute({"items": [s]}), "prismoidal_needs_odd_equal_spacing")
        ab(self, earthworks.compute({"items": [dict(s, method=None)]}), "missing_method")


F4 = {"sides_along_a": 2, "sides_along_b": 2, "bottom": 0, "top": 0}


class Formwork(unittest.TestCase):
    def test_column_beam_wall(self):
        r = formwork.compute({"elements": [
            {"id": "P", "a": L("0.3"), "b": L("0.4"), "h": L("3"), "count": 10, "formed": F4, "source": DOC},
            {"id": "V", "a": L("6"), "b": L("0.3"), "h": L("0.5"), "count": 1, "formed": {"sides_along_a": 2, "sides_along_b": 0, "bottom": 1, "top": 0},
             "side_height_reduction": D("0.2", "m")},
            {"id": "M", "a": L("5"), "b": L("0.2"), "h": L("3"), "count": 1, "formed": F4, "openings": [{"id": "j", "width": L("1"), "height": L("1.2"), "count": 1}],
             "deduction_rule": {"mode": "full", "source": DOC}, "reveals": True}]})
        self.assertTrue(r["ok"], r)
        a = {e["id"]: e["area_m2"] for e in r["elements"]}
        # column 2(0.3 + 0.4) 3 x 10 = 42; beam soffit 1.8 + sides 2 x 6 x 0.3 = 5.4; wall 31.2 - 2 x 1.2 + 4.4 x 0.2 = 29.68
        self.assertEqual((a["P"], a["V"], a["M"], r["total_contact_m2"]), ("42.000000", "5.400000", "29.680000", "77.080000"))
        self.assertFalse([k for e in r["elements"] for k in e if "volume" in k])    # concrete volume belongs to calculations.concrete_volume

    def test_refusals(self):
        ab(self, formwork.compute({"elements": [{"id": "P", "a": L("0.3"), "b": L("0.4"), "h": L("3"), "count": 1}]}), "missing_formed_faces")
        e = {"id": "M", "a": L("5"), "b": L("0.2"), "h": L("3"), "count": 1, "formed": F4, "openings": [{"id": "j", "width": L("1"), "height": L("1"), "count": 1}]}
        ab(self, formwork.compute({"elements": [e]}), "missing_deduction_rule")
        ab(self, formwork.compute({"elements": [dict(e, deduction_rule="full")]}), "missing_reveals")


class Rebar(unittest.TestCase):
    BARS = [{"mark": "A", "diameter": L("12", "mm"), "count": 10, "members": 2, "segments": [L("3")], "source": DOC},
            {"mark": "B", "diameter": L("8", "mm"), "count": 20, "members": 2, "source": DOC,
             "segments": [L("0.25"), L("0.45"), L("0.25"), L("0.45"), L("0.1"), L("0.1")], "bend_deduction": {"per_bend": D("16", "mm")}}]

    def test_schedule_mass_and_stock(self):
        r = rebar.compute({"waste_pct": "0", "bars": self.BARS, "stock": {"length": L("12")},
                           "mass": {"per_m": {"12": {"value": "0.888", "source": DS}, "8": {"value": "0.395", "source": DS}}}})
        self.assertTrue(r["ok"], r)
        m = {x["mark"]: x for x in r["marks"]}
        # B: 1.6 - 5 x 0.016 = 1.52 m x 40 = 60.8 m x 0.395 = 24.016; A: 60 m x 0.888 = 53.28; stock 12 m: A 4/bar -> 5, B 7/bar -> 6
        self.assertEqual((m["B"]["cut_length_m"], m["A"]["stock_bars"], m["B"]["stock_bars"], r["total_mass_kg"]), ("1.520000", 5, 6, "77.296000"))

    def test_density_path_is_flagged_rounded(self):
        r = rebar.compute({"waste_pct": "0", "bars": [{"mark": "C", "diameter": L("10", "mm"), "count": 1, "members": 1, "cut_length": D("1", "m")}],
                           "mass": {"steel_density": D("7850")}})
        self.assertEqual((r["marks"][0]["mass_per_m"], r["mass_per_m_rounded"]), ("0.616538", True))   # 0.19625 pi

    def test_refusals(self):
        ab(self, rebar.compute({"waste_pct": "0", "bars": self.BARS[:1]}), "missing_mass_basis")         # no default density
        b = dict(self.BARS[1]); b.pop("bend_deduction")
        ab(self, rebar.compute({"waste_pct": "0", "bars": [b], "mass": {"steel_density": D("7850")}}), "missing_bend_deduction")
        ab(self, rebar.compute({"waste_pct": "0", "bars": self.BARS[:1], "mass": {"per_m": {"8": D("0.395")}}}), "missing_mass_per_m")
        ab(self, rebar.compute({"waste_pct": "0", "bars": [dict(self.BARS[0], segments=[L("14")])], "mass": {"steel_density": D("7850")}, "stock": {"length": L("12")}}), "bar_longer_than_stock")


class Networks(unittest.TestCase):
    def test_pipe_cable_duct(self):
        r = networks.compute({"waste_pct": "10", "systems": [
            {"id": "AF", "kind": "pipe", "routes": [{"id": "r1", "unit": "m", "points": [[0, 0, 0], [5, 0, 0], [5, 3, 0], [5, 3, "2.5"]]}, {"id": "r2", "unit": "m", "points": [[0, 0], [3, 4]]}],
             "fittings": [{"type": "curva 90", "count": 2, "source": DOC}], "stock": {"length": L("4"), "joins_allowed": True}, "source": DOC},
            {"id": "C1", "kind": "cable", "routes": [{"id": "c%d" % i, "segments": [L(v)]} for i, v in enumerate(["40", "35", "30", "25"])],
             "terminal_allowance": {"per_end": D("0.5", "m"), "ends_per_route": 2}, "drum": {"length": L("100")}},
            {"id": "D1", "kind": "duct", "routes": [{"id": "d", "segments": [L("10")]}], "section": {"shape": "rect", "width": L("0.4"), "height": L("0.3")}}]})
        self.assertTrue(r["ok"], r)
        s = {x["id"]: x for x in r["systems"]}
        # pipe 10.5 + 5 (3-4-5, exact) = 15.5 x 1.1 = 17.05 -> 5 bars of 4 m
        self.assertEqual((s["AF"]["net_length_m"], s["AF"]["stock"]["bars"], s["AF"]["rounded"]), ("15.500000", 5, False))
        # circuits 41, 36, 31, 26 x 1.1 -> FFD on 100 m: [45.1 + 39.6], [34.1 + 28.6]
        self.assertEqual((s["C1"]["drums"]["count"], [d["load_m"] for d in s["C1"]["drums"]["loads"]]), (2, ["84.700000", "62.700000"]))
        self.assertEqual(s["D1"]["surface_m2"], "14.000000")                 # 2 (0.4 + 0.3) x 10

    def test_refusals(self):
        ab(self, networks.compute({"systems": [{"id": "x", "kind": "pipe", "routes": [{"segments": [L("1")]}]}]}), "missing_waste")
        ab(self, networks.compute({"waste_pct": "0", "systems": [{"id": "x", "kind": "gas_magic", "routes": [{"segments": [L("1")]}]}]}), "unknown_kind")
        ab(self, networks.compute({"waste_pct": "0", "systems": [{"id": "x", "kind": "cable", "routes": [{"segments": [L("120")]}], "drum": {"length": L("100")}}]}), "circuit_longer_than_drum")
        ab(self, networks.compute({"waste_pct": "0", "systems": [{"id": "x", "kind": "cable", "routes": [{"segments": [L("1")]}], "terminal_allowance": {"ends_per_route": 2}}]}), "missing_per_end")


class Openings(unittest.TestCase):
    def test_window_glass_and_door_trims(self):
        r = osch.compute({"items": [
            {"id": "J1", "kind": "window", "width": L("1.2"), "height": L("1.5"), "count": 4, "source": DS, "perimeter_joint": {"faces": 2},
             "glazing": {"columns": 2, "rows": 1, "mullion": L("60", "mm"), "frame_deduction": {"width": L("0.1"), "height": L("0.1"), "source": DS},
                         "glass": {"thickness_mm": "8", "mass_per_m2_per_mm": {"value": "2.5", "source": DS}}}},
            {"id": "P1", "kind": "door", "width": L("0.8"), "height": L("2.0"), "count": 3, "frame": {"sides": 3}, "architrave": {"faces": 2}}]})
        self.assertTrue(r["ok"], r)
        g = r["items"][0]["glazing"]   # pane (1.2 - 0.1 - 0.06)/2 = 0.52 x 1.4; 8 panes x 0.728 = 5.824 m2; x 8 mm x 2.5 = 116.48 kg
        self.assertEqual((g["pane_m"], g["area_m2"], g["mass_kg"]), (["0.520000", "1.400000"], "5.824000", "116.480000"))
        self.assertEqual((r["totals"]["frame_m"], r["totals"]["architrave_m"], r["totals"]["perimeter_joint_m"]), ("14.400000", "28.800000", "43.200000"))

    def test_refusals(self):
        w = {"id": "J", "kind": "window", "width": L("1.2"), "height": L("1.5"), "count": 1, "glazing": {"columns": 1, "rows": 1}}
        ab(self, osch.compute({"items": [w]}), "missing_frame_deduction")
        w["glazing"] = {"columns": 1, "rows": 1, "frame_deduction": {"width": L("0.1"), "height": L("0.1")}, "glass": {"thickness_mm": "8"}}
        ab(self, osch.compute({"items": [w]}), "missing_mass_per_m2_per_mm")


class SheetCoverage(unittest.TestCase):
    def test_roll_coverage_with_laps(self):
        r = consumption.compute({"surfaces": [{"id": "cob", "kind": "area", "gross_m2": "100", "source": DOC}],
                                 "layers": [{"id": "mem", "target": "surface:cob", "waste_pct": "5", "product": {"name": "membrana", "coats": 2, "pack": {"size": "1", "unit": "rolo"}, "source": DS,
                                             "sheet": {"unit": "rolo", "width": L("1"), "length": L("10"), "side_lap": L("10", "cm"), "end_lap": L("15", "cm"), "source": DS}}}]})
        self.assertTrue(r["ok"], r)
        x = r["layers"][0]   # 0.9 x 9.85 = 8.865 m2/roll; 100/8.865 x 2 = 22.56 x 1.05 = 23.69 -> 24 rolls
        self.assertEqual((x["declared_rate"]["value"], x["packs"]), ("8.865000", 24))
        sh = {"unit": "u", "width": L("1.2"), "length": L("2.6"), "side_lap": L("0"), "source": DS}
        q = consumption.compute({"surfaces": [{"id": "s", "kind": "area", "gross_m2": "10", "source": DOC}],
                                 "layers": [{"id": "pl", "target": "surface:s", "waste_pct": "0", "product": {"name": "placa", "coats": 1, "pack": {"size": "1", "unit": "u"}, "sheet": sh}}]})
        self.assertEqual(q["reason"], "missing_end_lap")


class Integration(unittest.TestCase):
    def test_contracts_engineering_family_and_pipeline(self):
        self.assertIn("Aurora Engineering", aua_defs.FAMILIES)
        cat, comps = cc.load(), cc.competences()["competences"]
        self.assertEqual(comps["structural_design"]["capabilities"], [])       # not implemented, by decision
        led = op.Ledger(tempfile.mkdtemp(prefix="omega-p3e-"))
        key = {"id": "k1", "scopes": ["calc"], "models": [], "engines": [], "daily_requests": 0}
        cases = ((earthworks, {"items": [PIT]}), (formwork, {"elements": [{"id": "P", "a": L("0.3"), "b": L("0.4"), "h": L("3"), "count": 1, "formed": F4}]}),
                 (rebar, {"waste_pct": "0", "bars": Rebar.BARS[:1], "mass": {"steel_density": D("7850")}}),
                 (networks, {"waste_pct": "0", "systems": [{"id": "x", "kind": "pipe", "routes": [{"segments": [L("3")]}]}]}),
                 (osch, {"items": [{"id": "P", "kind": "door", "width": L("0.8"), "height": L("2"), "count": 1, "frame": {"sides": 3}}]}))
        for mod, inp in cases:
            c = cat[mod.CONTRACT]
            self.assertEqual((c["contract_version"], cc.maturity(c, {}, {})["level"]), (mod.CONTRACT_VERSION, "EXPERIMENTAL"))
            r = op.run({"capability": mod.CONTRACT, "input": inp}, key, "a1b2c3d4e5f6", led, licences={})
            self.assertEqual(r["result_class"], "exploratory", (mod.CONTRACT, r.get("error"), r.get("clarification")))
            self.assertFalse(r["downstream_allowed"])


if __name__ == "__main__":
    unittest.main()
