"""Tiling cut list + SVG (tiling_export.py). Offline, deterministic."""
import copy, json, sys, unittest
from decimal import Decimal as D
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import tiling_export as te

REQ = json.loads((HERE.parent.parent / "docs" / "aurora-omega" / "evidence" / "tiling_layout_demo_request.json").read_text(encoding="utf-8"))


class Export(unittest.TestCase):
    @classmethod
    def setUpClass(cls): cls.r = te.export(copy.deepcopy(REQ))

    def test_pieces_match_the_verified_layout(self):
        r = self.r; self.assertTrue(r["ok"])
        self.assertEqual(r["counts"]["pieces"], r["layout"]["quantities"]["verified"])
        self.assertEqual(r["counts"]["full"], r["layout"]["chosen"]["full"])
        self.assertEqual(len(r["cut_list"]), r["layout"]["chosen"]["cut"])
        self.assertEqual(len({p["id"] for p in r["pieces"]}), len(r["pieces"]))           # traceable, unique ids

    def test_laid_areas_sum_to_tile_material_not_net_area(self):
        laid = sum(D(p["laid_area_m2"]) for p in self.r["pieces"])        # tile material only: joints are not tile
        self.assertLessEqual(abs(laid - D(self.r["layout"]["chosen"]["material_m2"])), D("0.000001") * len(self.r["pieces"]))
        self.assertLess(laid, D(self.r["layout"]["net_area_m2"]))

    def test_straight_cut_dimension_is_the_remainder(self):
        # 5 m wide, 0.60 m tile + 3 mm joint: 8 pitches = 4.824 m, keep 0.176 m on the last column
        keeps = {tuple(c["keep_m"]) for c in self.r["cut_list"] if c["kind"] == "cut_straight" and c["axis"] == "x"}
        self.assertIn(("0.176000", "0.300000"), keeps)

    def test_hole_notches_flagged_not_invented(self):
        notched = [c for c in self.r["cut_list"] if c.get("hole_ids")]
        self.assertEqual(len(notched), 4); self.assertTrue(all(c["needs_manual_marking"] and c["hole_ids"] == ["pilar"] for c in notched))

    def test_svg_one_polygon_per_piece_plus_hole_and_outline(self):
        svg = self.r["svg"]; self.assertTrue(svg.startswith("<svg"))
        self.assertEqual(svg.count("data-id="), self.r["counts"]["pieces"]); self.assertEqual(svg.count('data-hole="pilar"'), 1)
        self.assertIn("EXPERIMENTAL", svg)

    def test_deterministic(self):
        self.assertEqual(te.export(copy.deepcopy(REQ)), self.r)

    def test_abstention_passes_through_nothing_drawn(self):
        bad = dict(copy.deepcopy(REQ), breakage_pct="-1")
        r = te.export(bad); self.assertFalse(r["ok"]); self.assertNotIn("svg", r); self.assertNotIn("cut_list", r)


if __name__ == "__main__":
    unittest.main()
