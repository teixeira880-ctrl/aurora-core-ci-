"""Phase II engines: masonry, linear framing, roof planes. Hand-derived oracle values; nothing built in. Offline.
Run: python -B -m unittest discover -s tests -p 'test_omega_p2_engines.py'"""
import copy, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import p2_env  # noqa: F401
import masonry, framing, roof
import omega_pipeline as op
import capability_catalog as cc

L = lambda v, u="m": {"value": v, "unit": u}
DOC = {"kind": "document", "reference": "fixture"}
DS = {"kind": "manufacturer_datasheet", "reference": "FT fixture"}
BRICK = {"length": L("24", "cm"), "height": L("11.5", "cm"), "thickness": L("11.5", "cm"),
         "joint": {"bed": L("1", "cm"), "head": L("1", "cm")}, "solid": True, "source": DS}


def mreq(**kw):
    return dict({"wall": {"id": "p", "kind": "area", "gross_m2": "10", "source": DOC}, "units": copy.deepcopy(BRICK), "waste_pct": "0"}, **kw)


class Masonry(unittest.TestCase):
    def test_geometric_units_and_mortar(self):
        # 1 / (0.25 x 0.125) = 32 /m2; 10 m2 -> 320; mortar 10 x 0.115 x (1 - 0.24 x 0.115 x 32) = 0.13432 m3
        r = masonry.compute(mreq(mortar={"method": "geometric_solid", "waste_pct": "0"}))
        self.assertTrue(r["ok"], r)
        self.assertEqual((r["per_m2"]["value"], r["units"]["count"], r["mortar"]["joint_volume_m3"]), ("32.000000", 320, "0.134320"))

    def test_openings_rule_waste_and_packs(self):
        w = {"id": "p", "kind": "area", "gross_m2": "12", "source": DOC, "openings": [{"id": "j", "width": L("1"), "height": L("1.2"), "count": 1}],
             "deduction_rule": {"mode": "threshold", "threshold_m2": "1", "comparison": "gt", "basis": "per_opening", "deduct": "whole", "source": DOC}}
        r = masonry.compute(mreq(wall=w, waste_pct="5", pack={"size": 100}))
        # net 12 - 1.2 = 10.8; x 32 = 345.6; x 1.05 = 362.88 -> 363 units -> 4 packs of 100
        self.assertEqual((r["wall"]["net_m2"], r["units"]["exact"], r["units"]["count"], r["packs"]["count"]), ("10.800000", "362.880000", 363, 4))

    def test_declared_per_m2_and_non_terminating(self):
        r = masonry.compute(mreq(units={"per_m2": {"value": "10", "source": DS}}))
        self.assertEqual((r["units"]["count"], r["per_m2"]["how"]), (100, "declared"))
        u = dict(copy.deepcopy(BRICK), length=L("20", "cm"), height=L("20", "cm"), joint={"bed": L("1", "cm"), "head": L("1", "cm")})
        r = masonry.compute(mreq(units=u))            # 1/(0.21^2) = 10000/441 = 22.675... -> 226.75... -> 227
        self.assertEqual((r["per_m2"]["value"], r["units"]["count"]), ("10000/441", 227))

    def test_refusals(self):
        def ab(r, reason): self.assertFalse(r["ok"], r); self.assertEqual(r["reason"], reason)
        ab(masonry.compute(mreq(units=dict(BRICK, joint={"bed": L("1", "cm")}))), "missing_joint")
        u = copy.deepcopy(BRICK); u.pop("length"); ab(masonry.compute(mreq(units=u)), "missing_unit_dimension")    # no default block size
        q = mreq(); q.pop("waste_pct"); ab(masonry.compute(q), "missing_waste")                                         # ConstruPilot loss_pct default
        ab(masonry.compute(mreq(units=dict(BRICK, solid=False), mortar={"method": "geometric_solid", "waste_pct": "0"})), "mortar_not_derivable")
        ab(masonry.compute(mreq(units={"per_m2": {"value": "10", "source": DS}}, mortar={"method": "geometric_solid", "waste_pct": "0"})), "mortar_not_derivable")
        w = {"id": "p", "kind": "area", "gross_m2": "12", "openings": [{"id": "j", "width": L("1"), "height": L("1"), "count": 1}]}
        ab(masonry.compute(mreq(wall=w)), "missing_deduction_rule")


def run(**kw):
    return dict({"id": "w", "length": L("3.6"), "source": DOC,
                 "spaced": {"spacing": L("60", "cm"), "end_members": True, "member_length": L("2.6"), "stock_length": L("3")}}, **kw)


class Framing(unittest.TestCase):
    def test_spacing_end_members_and_lines(self):
        r = framing.compute({"waste_pct": "0", "runs": [run(lines={"count": 2, "stock_length": L("3"), "joins_allowed": True})]})
        x = r["runs"][0]                    # 3.6/0.6 = 6 -> 7 studs incl. both ends; 1 piece per 3 m bar; tracks 7.2 m -> 3 bars
        self.assertEqual((x["spaced"]["members"], x["spaced"]["bars"], x["lines"]["bars"]), (7, 7, 3))
        r = framing.compute({"waste_pct": "0", "runs": [run(spaced=dict(run()["spaced"], end_members=False))]})
        self.assertEqual(r["runs"][0]["spaced"]["members"], 5)          # interior only: 0.6 .. 3.0

    def test_non_multiple_length_cutting_and_kerf(self):
        sp = {"spacing": L("40", "cm"), "end_members": True, "member_length": L("1.2"), "stock_length": L("4.8"), "kerf": L("3", "mm")}
        r = framing.compute({"waste_pct": "10", "runs": [run(length=L("5"), spaced=sp)]})
        x = r["runs"][0]["spaced"]          # ceil(12.5) + 1 = 14; pieces/bar floor(4.803/1.203) = 3; 14 x 1.1 = 15.4 -> ceil(15.4/3) = 6
        self.assertEqual((x["members"], x["pieces_per_bar"], x["bars"]), (14, 3, 6))

    def test_refusals(self):
        def ab(r, reason): self.assertFalse(r["ok"], r); self.assertEqual(r["reason"], reason)
        ab(framing.compute({"runs": [run()]}), "missing_waste")
        sp = run()["spaced"]; sp.pop("end_members")
        ab(framing.compute({"waste_pct": "0", "runs": [run(spaced=sp)]}), "missing_layout_convention")
        sp = run()["spaced"]; sp.pop("spacing")
        ab(framing.compute({"waste_pct": "0", "runs": [run(spaced=sp)]}), "missing_spacing")              # ConstruPilot 1.7 ml/m2 studs ratio
        ab(framing.compute({"waste_pct": "0", "runs": [run(spaced=dict(run()["spaced"], member_length=L("3.2")))]}), "member_longer_than_stock")
        ab(framing.compute({"waste_pct": "0", "runs": [run(spaced=None, lines={"count": 1, "stock_length": L("3"), "joins_allowed": False})]}), "line_longer_than_stock")


class Roof(unittest.TestCase):
    def test_percent_exact_triangle_and_degrees(self):
        r = roof.compute({"planes": [{"id": "a", "projected_m2": "40", "slope": {"value": "75", "unit": "%"}, "run": L("4"), "source": DOC},
                                     {"id": "b", "projected_m2": "40", "slope": {"value": "30", "unit": "deg"}, "run": L("4")}]})
        a, b = r["planes"]
        self.assertEqual((a["true_area_m2"], a["rise_m"], a["slope_length_m"]), ("50.000000000", "3.000000000", "5.000000000"))   # 3-4-5
        self.assertEqual((b["true_area_m2"], b["rise_m"]), ("46.188021535", "2.309401077"))   # 40/cos30 = 80/sqrt3; 4 tan30 = 4/sqrt3
        self.assertTrue(r["validation"]["passed"]); self.assertEqual(r["evidence_basis"], "unverified")   # plane b has no source

    def test_flat_and_refusals(self):
        r = roof.compute({"planes": [{"id": "f", "projected_m2": "20", "slope": {"value": "0", "unit": "deg"}}]})
        self.assertEqual((r["planes"][0]["true_area_m2"], r["planes"][0]["rounded"]), ("20.000000000", False))
        for p, reason in (({"id": "x", "projected_m2": "20"}, "missing_slope"),                              # ConstruPilot treats it as 0
                          ({"id": "x", "projected_m2": "20", "slope": {"value": "86", "unit": "deg"}}, "out_of_bounds"),
                          ({"id": "x", "projected_m2": "20", "slope": {"value": "30", "unit": "grad"}}, "unit_unknown")):
            self.assertEqual(roof.compute({"planes": [p]})["reason"], reason)


class Integration(unittest.TestCase):
    def test_contracts_and_pipeline(self):
        cat = cc.load()
        led = op.Ledger(tempfile.mkdtemp(prefix="omega-p2e-"))
        k = {"id": "k1", "scopes": ["calc"], "models": [], "engines": [], "daily_requests": 0}
        for mod, inp in ((masonry, mreq()), (framing, {"waste_pct": "0", "runs": [run()]}),
                         (roof, {"planes": [{"id": "a", "projected_m2": "40", "slope": {"value": "75", "unit": "%"}}]})):
            c = cat[mod.CONTRACT]
            self.assertEqual((c["contract_version"], cc.maturity(c, {}, {})["level"]), (mod.CONTRACT_VERSION, "EXPERIMENTAL"))
            r = op.run({"capability": mod.CONTRACT, "input": inp}, k, "a1b2c3d4e5f6", led, licences={})
            self.assertEqual(r["result_class"], "exploratory", (mod.CONTRACT, r.get("error"), r.get("clarification")))
            self.assertFalse(r["downstream_allowed"])


if __name__ == "__main__":
    unittest.main()
