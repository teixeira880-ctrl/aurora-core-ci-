"""Tiling gen 2 (geometric layout). Expected values are derived BY HAND in the comments (independent of the engine).
Run: python -m unittest discover -s aurora_unified/tests -p 'test_omega_*.py'"""
import copy, json, math, sys, unittest
from fractions import Fraction as F
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import tiling_layout as tl

BASE = {"tile": {"a": {"value": "60", "unit": "cm"}, "b": {"value": "30", "unit": "cm"}}, "joint": {"value": "3", "unit": "mm"},
        "breakage_pct": "5", "pieces_per_box": 6}
ONE = {"options": {"patterns": ["straight"], "orientations": ["a_along_x"], "origins": ["corner"]}}


def req(outline, unit="m", **kw):
    r = dict(copy.deepcopy(BASE), surface={"unit": unit, "outline": outline}); r.update(copy.deepcopy(ONE)); r.update(kw)
    return r


def rect_m(w, h): return [["0", "0"], [w, "0"], [w, h], ["0", h]]


class Rectangles(unittest.TestCase):
    def test_hand_counted_room(self):
        # 4.20 x 3.00 m, tile 0.60 x 0.30, joint 3 mm: pitch 0.603 / 0.303.
        # columns: 6 full (6 x 0.603 = 3.618) + 1 cut of 0.582; rows: 9 full (2.727) + 1 cut of 0.273
        r = tl.compute(req(rect_m("4.2", "3")))
        self.assertTrue(r["ok"], r)
        c = r["chosen"]
        self.assertEqual((c["full"], c["cut"], c["straight_cuts"]), (54, 16, 15))       # corner piece has two cuts
        q = r["quantities"]
        self.assertEqual(q["layout_pieces"], 70)
        self.assertEqual(q["area_estimate"], math.ceil(F("12.6") / (F("0.603") * F("0.303"))))   # 69
        # material = 54 x 0.18 + 6 x 0.6 x 0.273 + 9 x 0.582 x 0.3 + 0.582 x 0.273
        mat = 54 * F("0.18") + 6 * F("0.6") * F("0.273") + 9 * F("0.582") * F("0.3") + F("0.582") * F("0.273")
        self.assertEqual(c["material_m2"], "%.6f" % float(mat))
        self.assertEqual(q["lower_bound"], math.ceil(mat / F("0.18")))                    # 70
        self.assertEqual(q["recommended_order"], math.ceil(70 * F(105, 100)))              # 74
        self.assertEqual(q["boxes"], math.ceil(F(74, 6)))                                  # 13
        self.assertEqual(q["verified"], 70)

    def test_exact_fit_has_no_cuts(self):
        # 2 x 0.303 - 0.003 = 0.603 wide, 3 x 0.303 - 0.003 = 0.906 deep with a 0.30 x 0.30 tile -> 2 x 3 full tiles
        r = tl.compute(req(rect_m("0.603", "0.906"), tile={"a": {"value": "300", "unit": "mm"}, "b": {"value": "300", "unit": "mm"}}))
        self.assertEqual((r["chosen"]["full"], r["chosen"]["cut"]), (6, 0))
        self.assertEqual(r["quantities"]["lower_bound"], 6)

    def test_units_do_not_change_result(self):
        a = tl.compute(req(rect_m("4.2", "3")))
        b = tl.compute(req([["0", "0"], ["4200", "0"], ["4200", "3000"], ["0", "3000"]], unit="mm"))
        self.assertEqual(a["quantities"], b["quantities"])


class Irregular(unittest.TestCase):
    L = [["0", "0"], ["5", "0"], ["5", "2"], ["3", "2"], ["3", "4"], ["0", "4"]]

    def test_l_shape_and_invariants(self):
        r = tl.compute(req(self.L))
        self.assertTrue(r["ok"], r); self.assertTrue(r["validation"]["passed"])
        q = r["quantities"]
        self.assertLessEqual(q["lower_bound"], q["layout_pieces"])
        self.assertEqual(r["net_area_m2"], "16.000000")

    def test_grid_aligned_l_hand_count(self):
        # tile 0.3 x 0.3, joint 0: L of 0.9 x 0.6 plus 0.3 x 0.3 on top-left -> 6 + 1 = 7 full tiles, no cuts
        r = tl.compute(req([["0", "0"], ["0.9", "0"], ["0.9", "0.6"], ["0.3", "0.6"], ["0.3", "0.9"], ["0", "0.9"]],
                           tile={"a": {"value": "30", "unit": "cm"}, "b": {"value": "30", "unit": "cm"}}, joint={"value": "0", "unit": "mm"}))
        self.assertEqual((r["chosen"]["full"], r["chosen"]["cut"]), (7, 0))

    def test_trapezoid_angled_edge(self):
        r = tl.compute(req([["0", "0"], ["3", "0"], ["2", "2"], ["0", "2"]]))
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["net_area_m2"], "5.000000")
        self.assertLess(r["chosen"]["straight_cuts"], r["chosen"]["cut"])                  # angled cuts are not straight

    def test_obstacle_and_opening(self):
        # pillar exactly on one tile footprint (0.3 x 0.3 tile, no joint) removes exactly that tile
        base = dict(tile={"a": {"value": "30", "unit": "cm"}, "b": {"value": "30", "unit": "cm"}}, joint={"value": "0", "unit": "mm"})
        r0 = tl.compute(req(rect_m("1.2", "0.9"), **base))
        r1 = tl.compute(req(rect_m("1.2", "0.9"), holes=[{"kind": "obstacle", "unit": "m", "outline": [["0.3", "0.3"], ["0.6", "0.3"], ["0.6", "0.6"], ["0.3", "0.6"]]}], **base))
        self.assertEqual((r0["chosen"]["full"], r1["chosen"]["full"], r1["chosen"]["cut"]), (12, 11, 0))
        # an off-grid pillar turns the tiles it touches into cut pieces
        r2 = tl.compute(req(rect_m("1.2", "0.9"), holes=[{"kind": "obstacle", "unit": "m", "outline": [["0.4", "0.4"], ["0.5", "0.4"], ["0.5", "0.5"], ["0.4", "0.5"]]}], **base))
        self.assertEqual((r2["chosen"]["full"], r2["chosen"]["cut"]), (11, 1))
        self.assertEqual(r2["net_area_m2"], "1.070000")


class Alternatives(unittest.TestCase):
    def test_compares_and_picks_minimum(self):
        r = tl.compute(dict(copy.deepcopy(BASE), surface={"unit": "m", "outline": rect_m("4.2", "3")}))
        alts = r["alternatives"]
        self.assertEqual(len(alts), 3 * 2 * 3)
        self.assertEqual(r["chosen"]["layout_pieces"], min(a["layout_pieces"] for a in alts))
        self.assertEqual(r["chosen"], alts[0])

    def test_deterministic(self):
        a = tl.compute(dict(copy.deepcopy(BASE), surface={"unit": "m", "outline": Irregular.L}))
        b = tl.compute(dict(copy.deepcopy(BASE), surface={"unit": "m", "outline": Irregular.L}))
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))


class Reuse(unittest.TestCase):
    def test_reuse_bounds_and_default_off(self):
        plain = tl.compute(req(Irregular.L))
        self.assertNotIn("with_reuse", plain["quantities"])                                   # never assumed
        r = tl.compute(req(Irregular.L, options=dict(ONE["options"], reuse_offcuts=True, kerf={"value": "2", "unit": "mm"})))
        q = r["quantities"]
        self.assertLessEqual(q["lower_bound"], q["with_reuse"]); self.assertLessEqual(q["with_reuse"], q["layout_pieces"])
        self.assertEqual(q["order_basis"], "layout_pieces (no offcut reuse assumed)")

    def test_offcuts_too_small_are_not_reused(self):
        # hand case: remainders are 0.016 x 0.3 and 0.6 x 0.025: nothing fits another cut piece
        r = tl.compute(req(rect_m("4.2", "3"), options=dict(ONE["options"], reuse_offcuts=True, kerf={"value": "2", "unit": "mm"})))
        self.assertEqual(r["quantities"]["with_reuse"], 70)

    def test_complementary_offcut_is_reused(self):
        # 0.9 x 0.3 strip, tile 0.6 x 0.3, joint 0, kerf 0: pieces 0.6 + 0.3; a second strip needs another 0.3 piece:
        # room 0.9 x 0.6 -> per row 1 full + one 0.3 cut; the first cut leaves 0.3 which serves the second -> 4 tiles -> 3
        o = dict(ONE["options"], reuse_offcuts=True, kerf={"value": "0", "unit": "mm"})
        r = tl.compute(req(rect_m("0.9", "0.6"), joint={"value": "0", "unit": "mm"}, options=o))
        self.assertEqual((r["quantities"]["layout_pieces"], r["quantities"]["with_reuse"]), (4, 3))
        self.assertEqual(r["quantities"]["lower_bound"], 3)

    def test_order_with_reuse_must_be_explicit(self):
        o = dict(ONE["options"], reuse_offcuts=True, kerf={"value": "0", "unit": "mm"}, order_with_reuse=True)
        r = tl.compute(req(rect_m("0.9", "0.6"), joint={"value": "0", "unit": "mm"}, options=o))
        self.assertEqual(r["quantities"]["recommended_order"], math.ceil(3 * F(105, 100)))


class Abstentions(unittest.TestCase):
    def no(self, r, reason):
        out = tl.compute(r); self.assertFalse(out["ok"], out); self.assertEqual(out["reason"], reason, out)

    def test_geometry(self):
        self.no(req([["0", "0"], ["1", "1"], ["1", "0"], ["0", "1"]]), "self_intersecting")
        self.no(req([["0", "0"], ["1", "0"], ["2", "0"]]), "zero_area")
        h = lambda pts: {"kind": "obstacle", "unit": "m", "outline": pts}
        self.no(req(rect_m("2", "2"), holes=[h([["0.1", "0.1"], ["0.9", "0.1"], ["0.5", "0.4"], ["0.9", "0.9"], ["0.1", "0.9"]])]), "concave_hole")
        self.no(req(rect_m("2", "2"), holes=[h([["1.5", "1.5"], ["2.5", "1.5"], ["2.5", "2.5"], ["1.5", "2.5"]])]), "hole_outside_surface")
        sq = [["0.2", "0.2"], ["0.8", "0.2"], ["0.8", "0.8"], ["0.2", "0.8"]]
        self.no(req(rect_m("2", "2"), holes=[h(sq), h([["0.5", "0.5"], ["1", "0.5"], ["1", "1"], ["0.5", "1"]])]), "holes_overlap")
        self.no(req(rect_m("2", "2"), holes=[{"unit": "m", "outline": sq}]), "missing_kind")

    def test_inputs(self):
        r = req(rect_m("2", "2")); r.pop("breakage_pct"); self.no(r, "missing_breakage")
        r = req(rect_m("2", "2")); r.pop("joint"); self.no(r, "missing_joint")
        r = req(rect_m("2", "2")); r["surface"].pop("unit"); self.no(r, "unit_missing")
        self.no(req([["0", "0"], ["1,5", "0"], ["1", "1"]]), "invalid_number")
        self.no(req(rect_m("2", "2"), options={"patterns": ["herringbone"]}), "unsupported_pattern")
        self.no(req(rect_m("2", "2"), options={"reuse_offcuts": True}), "missing_kerf")
        self.no(req(rect_m("900", "900")), "too_much_work")
        big = dict(copy.deepcopy(BASE), surface={"unit": "m", "outline": rect_m("30", "20")})      # ~3500 cells x 18 alternatives
        self.assertEqual(tl.compute(big)["reason"], "too_much_work")
        self.assertTrue(tl.compute(dict(big, **copy.deepcopy(ONE)))["ok"])                         # one alternative fits


def oracle(rects, holes, w, h, joint):
    """Independent count for RECTILINEAR cases: the surface is given as disjoint axis-aligned rectangles and holes as
    rectangles; per tile, laid area = sum of rectangle overlaps - hole overlaps. No clipping, no ray casting."""
    ov = lambda a, b: max(F(0), min(a[2], b[2]) - max(a[0], b[0])) * max(F(0), min(a[3], b[3]) - max(a[1], b[1]))
    X1, Y1 = max(r[2] for r in rects), max(r[3] for r in rects)
    full = cut = 0
    i = 0
    while i * (w + joint) < X1:
        j = 0
        while j * (h + joint) < Y1:
            t = (i * (w + joint), j * (h + joint), i * (w + joint) + w, j * (h + joint) + h)
            a = sum(ov(t, r) for r in rects) - sum(ov(t, x) for x in holes)
            if a == w * h: full += 1
            elif a > 0: cut += 1
            j += 1
        i += 1
    return full, cut


class Oracle(unittest.TestCase):
    def test_demo_l_with_pillar_full_and_cut(self):
        # the published demo: L = [0,5]x[0,2] + [0,3]x[2,4], pillar [1,1.3]^2, tile 0.6 x 0.3, joint 0.003
        rects = [(F(0), F(0), F(5), F(2)), (F(0), F(2), F(3), F(4))]
        hole = [(F(1), F(1), F("1.3"), F("1.3"))]
        full, cut = oracle(rects, hole, F("0.6"), F("0.3"), F("0.003"))
        r = tl.compute(req(Irregular.L, holes=[{"kind": "obstacle", "unit": "cm", "outline": [["100", "100"], ["130", "100"], ["130", "130"], ["100", "130"]]}]))
        self.assertEqual((r["chosen"]["full"], r["chosen"]["cut"]), (full, cut))
        self.assertEqual(r["quantities"]["layout_pieces"], full + cut)

    def test_rectangles_of_several_sizes(self):
        for W, H, a, b, j in (("4.2", "3", "0.6", "0.3", "0.003"), ("2.35", "1.1", "0.45", "0.45", "0.002"), ("1", "1", "0.2", "0.1", "0")):
            r = tl.compute(req(rect_m(W, H), tile={"a": {"value": a, "unit": "m"}, "b": {"value": b, "unit": "m"}}, joint={"value": j, "unit": "m"}))
            self.assertEqual((r["chosen"]["full"], r["chosen"]["cut"]), oracle([(F(0), F(0), F(W), F(H))], [], F(a), F(b), F(j)), (W, H, a, b, j))


class EveryAlternativeVerifies(unittest.TestCase):
    def test_all_alternatives_pass_the_independent_check(self):
        # regression: an outline edge falling inside a joint left pitch cells out of the partition (found at 12 x 10 m)
        for outline in (rect_m("12", "10"), Irregular.L, [["0", "0"], ["3", "0"], ["2", "2"], ["0", "2"]]):
            p = tl.parse(dict(copy.deepcopy(BASE), surface={"unit": "m", "outline": outline}))
            for pa in tl.PATTERNS:
                for o in tl.ORIENTATIONS:
                    for og in tl.ORIGINS:
                        v = tl.verify(p, tl._layout(p, pa, o, og)); self.assertTrue(v["passed"], (outline, pa, o, og, v))


class Verification(unittest.TestCase):
    def test_tampered_layout_fails(self):
        p = tl.parse(req(Irregular.L))
        best = tl._layout(p, "straight", "a_along_x", "corner")
        self.assertTrue(tl.verify(p, best)["passed"])
        self.assertFalse(tl.verify(p, dict(best, full=best["full"] + 1))["passed"])
        self.assertFalse(tl.verify(p, dict(best, material_m2=best["material_m2"] * 2))["passed"])

    def test_gen1_untouched(self):
        import tiling
        self.assertEqual(tiling.METHOD, "area_based_estimate")


if __name__ == "__main__":
    unittest.main()
