"""Omega phase II, first increment: ceramic tiling area-based estimate (aurora_unified/tiling.py). Pure; no network, no model.
Oracles are computed by hand in the comments; nothing here is compared against the engine's own output."""
import copy, json, re, sys, unittest
from decimal import Decimal
from pathlib import Path
import p2_env  # noqa: F401  (puts aurora_unified on sys.path, disposable data dir)
import tiling  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]


def Q(v, u): return {"value": v, "unit": u}


def floor_case(**over):
    # Floor 4.00 m x 3.00 m = 12 m2; tile 30x30 cm; joint 2 mm -> module 0.302^2 = 0.091204 m2
    r = {"surfaces": [{"id": "floor", "kind": "floor", "a": Q("4.00", "m"), "b": Q("3.00", "m")}],
         "tile": {"a": Q("30", "cm"), "b": Q("30", "cm")}, "joint": Q("2", "mm"),
         "waste_pct": "10", "pieces_per_box": "11", "layout": "straight"}
    r.update(over); return r


class Oracles(unittest.TestCase):
    def test_floor_with_joint_and_waste(self):
        r = tiling.estimate(floor_case())
        self.assertTrue(r["ok"], r)
        self.assertEqual(Decimal(r["net_area_m2"]), Decimal("12"))
        self.assertEqual(Decimal(r["module_area_m2"]), Decimal("0.091204"))
        # need 13.2 m2: 144 x 0.091204 = 13.133376 < 13.2 <= 145 x 0.091204 = 13.22458
        self.assertEqual(r["pieces"], 145)
        # 131 x 0.091204 = 11.947724 < 12 <= 132 x 0.091204 = 12.038928
        self.assertEqual(r["pieces_without_waste"], 132)
        self.assertEqual(r["boxes"], 14)                                   # 145 / 11 = 13.18 -> 14
        self.assertEqual(Decimal(r["purchased_area_m2"]), Decimal("13.86"))  # 14 x 11 x 0.09
        self.assertTrue(r["validation"]["ok"]); self.assertTrue(r["deterministic"])
        self.assertEqual((r["method"], r["status"]), ("area_based_estimate", "EXPERIMENTAL"))

    def test_exact_integer_boundary_is_not_bumped(self):
        # 3 m x 2 m = 6 m2, tile 50x50 cm, no joint, no waste -> exactly 24 pieces, 6 boxes of 4, 6 m2 purchased
        r = tiling.estimate({"surfaces": [{"kind": "floor", "a": Q("3", "m"), "b": Q("2", "m")}], "tile": {"a": Q("50", "cm"), "b": Q("50", "cm")},
                             "joint": Q("0", "mm"), "waste_pct": "0", "pieces_per_box": "4", "layout": "straight"})
        self.assertTrue(r["ok"], r)
        self.assertEqual((r["pieces"], r["pieces_without_waste"], r["boxes"]), (24, 24, 6))
        self.assertEqual(Decimal(r["purchased_area_m2"]), Decimal("6"))
        self.assertIn("tiling.joint", [w["rule_id"] for w in r["warnings"]])   # joint 0 is computed but flagged

    def test_wall_with_door_opening(self):
        # wall 3.00 x 2.50 = 7.5; door 0.80 x 2.00 = 1.6; net 5.9; tile 20x20 cm, joint 3 mm -> module 0.203^2 = 0.041209
        # waste 5 %: need 6.195; 150 x 0.041209 = 6.18135 < 6.195 <= 151 x 0.041209 = 6.222559 -> 151
        # no waste: 143 x 0.041209 = 5.892887 < 5.9 <= 144 x 0.041209 = 5.934096 -> 144; boxes ceil(151/25) = 7; 7 x 25 x 0.04 = 7
        r = tiling.estimate({"surfaces": [{"id": "wall-n", "kind": "wall", "a": Q("3.00", "m"), "b": Q("2.50", "m"),
                                           "openings": [{"id": "door", "a": Q("0.80", "m"), "b": Q("2.00", "m")}]}],
                             "tile": {"a": Q("200", "mm"), "b": Q("200", "mm")}, "joint": Q("3", "mm"),
                             "waste_pct": "5", "pieces_per_box": "25", "layout": "straight"})
        self.assertTrue(r["ok"], r)
        s = r["surfaces"][0]
        self.assertEqual((Decimal(s["gross_m2"]), Decimal(s["openings_m2"]), Decimal(s["net_m2"])), (Decimal("7.5"), Decimal("1.6"), Decimal("5.9")))
        self.assertEqual((r["pieces"], r["pieces_without_waste"], r["boxes"]), (151, 144, 7))
        self.assertEqual(Decimal(r["purchased_area_m2"]), Decimal("7"))

    def test_several_surfaces_round_once_on_the_total(self):
        # two floors of 1 m2 each, tile 1 m2-module 0.3x0.3 no joint (0.09): per surface ceil(11.1) = 12 each = 24,
        # on the total ceil(2/0.09 = 22.2) = 23 -> the engine rounds once on the total (documented)
        surf = [{"id": "a", "kind": "floor", "a": Q("1", "m"), "b": Q("1", "m")}, {"id": "b", "kind": "floor", "a": Q("1", "m"), "b": Q("1", "m")}]
        r = tiling.estimate(floor_case(surfaces=surf, joint=Q("0", "mm"), waste_pct="0"))
        self.assertEqual(r["pieces"], 23)


class Invariance(unittest.TestCase):
    def test_same_quantities_in_m_cm_mm(self):
        a = tiling.estimate(floor_case())
        b = tiling.estimate(floor_case(surfaces=[{"id": "floor", "kind": "floor", "a": Q("400", "cm"), "b": Q("3000", "mm")}],
                                       tile={"a": Q("0.3", "m"), "b": Q("300", "mm")}, joint=Q("0.2", "cm")))
        c = tiling.estimate(floor_case(surfaces=[{"id": "floor", "kind": "floor", "a": Q("4", "metros"), "b": Q("30", "decímetros")}],
                                       tile={"a": Q("30", "centímetros"), "b": Q("0.0003", "km")}, joint=Q("2", "milímetros")))
        for x in (b, c):
            self.assertTrue(x["ok"], x)
            for k in ("pieces", "pieces_without_waste", "boxes"): self.assertEqual(x[k], a[k], k)
            for k in ("net_area_m2", "module_area_m2", "purchased_area_m2"): self.assertEqual(Decimal(x[k]), Decimal(a[k]), k)

    def test_tile_orientation_and_surface_order_do_not_matter(self):
        a = tiling.estimate(floor_case(tile={"a": Q("60", "cm"), "b": Q("30", "cm")}))
        b = tiling.estimate(floor_case(tile={"a": Q("30", "cm"), "b": Q("60", "cm")}))
        self.assertEqual(a["pieces"], b["pieces"])
        s1 = [{"id": "x", "kind": "floor", "a": Q("2", "m"), "b": Q("3", "m")}, {"id": "y", "kind": "wall", "a": Q("1.5", "m"), "b": Q("2.4", "m")}]
        self.assertEqual(tiling.estimate(floor_case(surfaces=s1))["pieces"], tiling.estimate(floor_case(surfaces=s1[::-1]))["pieces"])


class Monotonicity(unittest.TestCase):
    def test_more_waste_never_fewer_pieces(self):
        prev = -1
        for w in ("0", "0.5", "1", "5", "7.5", "10", "15", "25", "50", "100"):
            n = tiling.estimate(floor_case(waste_pct=w))["pieces"]; self.assertGreaterEqual(n, prev, w); prev = n

    def test_more_area_never_fewer_pieces(self):
        prev = -1
        for a in ("0.5", "1", "1.01", "2.37", "4", "4.001", "10", "99.999"):
            n = tiling.estimate(floor_case(surfaces=[{"kind": "floor", "a": Q(a, "m"), "b": Q("3", "m")}]))["pieces"]
            self.assertGreaterEqual(n, prev, a); prev = n

    def test_wider_joint_or_bigger_tile_never_more_pieces(self):
        prev = 10 ** 9
        for j in ("0", "1", "2", "3", "5", "10", "20"):
            n = tiling.estimate(floor_case(joint=Q(j, "mm")))["pieces"]; self.assertLessEqual(n, prev, j); prev = n
        prev = 10 ** 9
        for t in ("10", "20", "30", "45", "60", "120"):
            n = tiling.estimate(floor_case(tile={"a": Q(t, "cm"), "b": Q(t, "cm")}))["pieces"]; self.assertLessEqual(n, prev, t); prev = n

    def test_opening_never_increases_pieces(self):
        base = tiling.estimate(floor_case())["pieces"]
        r = tiling.estimate(floor_case(surfaces=[{"kind": "floor", "a": Q("4", "m"), "b": Q("3", "m"), "openings": [{"a": Q("1", "m"), "b": Q("1", "m")}]}]))
        self.assertLessEqual(r["pieces"], base)


class AdversarialNumbers(unittest.TestCase):
    BAD = ["1,240", "1.240e3", "1e3", "-3", "+3", "1_000", "１２", "٣", "nan", "NaN", "inf", "Infinity", "", " 4", "4 ", "0x10",
           "9" * 10, "1.1234567", "1.", ".5", "1..2", "1 240", "1.240.000", "4,20", "3/4", "½"]

    def test_bad_number_strings_abstain(self):
        for v in self.BAD:
            r = tiling.estimate(floor_case(surfaces=[{"kind": "floor", "a": Q(v, "m"), "b": Q("3", "m")}]))
            self.assertFalse(r["ok"], v); self.assertEqual(r["reason"], "invalid_number", (v, r))

    def test_non_string_numbers_abstain(self):
        for v in (4.2, True, False, None, [4], {"v": 4}, Decimal("4")):
            r = tiling.estimate(floor_case(waste_pct=v))
            self.assertFalse(r["ok"], v)
            self.assertIn(r["reason"], ("invalid_number", "missing_waste"), (v, r))
        self.assertTrue(tiling.estimate(floor_case(waste_pct=10))["ok"])         # an int is exact: accepted

    def test_hard_bounds(self):
        cases = [floor_case(surfaces=[{"kind": "floor", "a": Q("2000", "m"), "b": Q("3", "m")}]),
                 floor_case(tile={"a": Q("0", "mm"), "b": Q("300", "mm")}), floor_case(tile={"a": Q("6", "m"), "b": Q("3", "m")}),
                 floor_case(waste_pct="150"), floor_case(joint=Q("6", "cm")), floor_case(pieces_per_box="0"),
                 floor_case(pieces_per_box="20000")]
        for c in cases:
            r = tiling.estimate(c); self.assertFalse(r["ok"]); self.assertEqual(r["reason"], "out_of_bounds", r)

    def test_pieces_per_box_must_be_whole(self):
        for v in ("2.5", "-1", "1e2", 2.0, True):
            r = tiling.estimate(floor_case(pieces_per_box=v)); self.assertFalse(r["ok"], v); self.assertEqual(r["reason"], "invalid_number")

    def test_largest_valid_inputs_stay_exact_and_fast(self):
        big = [{"id": "s%d" % i, "kind": "floor", "a": Q("999.999999", "m"), "b": Q("999.999999", "m")} for i in range(200)]
        r = tiling.estimate(floor_case(surfaces=big, tile={"a": Q("1", "mm"), "b": Q("1", "mm")}, joint=Q("0", "mm"), waste_pct="99.999999"))
        self.assertTrue(r["ok"], r); self.assertTrue(r["validation"]["ok"])
        self.assertEqual(r["pieces"] > 10 ** 14, True)


class Abstentions(unittest.TestCase):
    def test_no_defaults_for_required_choices(self):
        for key, reason in (("waste_pct", "missing_waste"), ("joint", "missing_joint"), ("layout", "missing_layout"),
                            ("pieces_per_box", "missing_pieces_per_box"), ("surfaces", "missing_surfaces"), ("tile", "missing_tile")):
            req = floor_case(); del req[key]
            r = tiling.estimate(req); self.assertFalse(r["ok"]); self.assertEqual(r["reason"], reason)
            self.assertEqual(r["field"], key); self.assertTrue(r["message"])

    def test_units_are_never_assumed(self):
        r = tiling.estimate(floor_case(joint={"value": "3"})); self.assertEqual(r["reason"], "unit_missing")
        r = tiling.estimate(floor_case(joint=Q("3", ""))); self.assertEqual(r["reason"], "unit_missing")
        r = tiling.estimate(floor_case(joint=Q("3", "in"))); self.assertEqual(r["reason"], "unit_unknown")
        r = tiling.estimate(floor_case(tile={"a": Q("0.09", "m2"), "b": Q("30", "cm")})); self.assertEqual(r["reason"], "wrong_dimension")
        r = tiling.estimate(floor_case(joint=Q("3", "%"))); self.assertEqual(r["reason"], "wrong_dimension")

    def test_geometry_and_layout(self):
        self.assertEqual(tiling.estimate(floor_case(layout="diagonal"))["reason"], "unsupported_layout")
        big_op = [{"kind": "wall", "a": Q("3", "m"), "b": Q("2.5", "m"), "openings": [{"a": Q("3.5", "m"), "b": Q("1", "m")}]}]
        self.assertEqual(tiling.estimate(floor_case(surfaces=big_op))["reason"], "opening_larger_than_surface")
        rotated = [{"kind": "wall", "a": Q("3", "m"), "b": Q("2.5", "m"), "openings": [{"a": Q("2.5", "m"), "b": Q("0.5", "m")}]}]
        self.assertTrue(tiling.estimate(floor_case(surfaces=rotated))["ok"])       # fits once rotated
        full = [{"kind": "wall", "a": Q("2", "m"), "b": Q("2", "m"), "openings": [{"a": Q("2", "m"), "b": Q("1", "m")}, {"a": Q("2", "m"), "b": Q("1", "m")}]}]
        self.assertEqual(tiling.estimate(floor_case(surfaces=full))["reason"], "openings_exceed_surface")
        zero = [{"kind": "wall", "a": Q("2", "m"), "b": Q("2", "m"), "openings": [{"a": Q("0", "m"), "b": Q("1", "m")}]}]
        self.assertEqual(tiling.estimate(floor_case(surfaces=zero))["reason"], "non_positive")
        self.assertEqual(tiling.estimate(floor_case(surfaces=[{"a": Q("1", "m"), "b": Q("1", "m")}]))["reason"], "missing_kind")
        dup = [{"id": "x", "kind": "floor", "a": Q("1", "m"), "b": Q("1", "m")}] * 2
        self.assertEqual(tiling.estimate(floor_case(surfaces=dup))["reason"], "invalid_request")
        many = [{"id": str(i), "kind": "floor", "a": Q("1", "m"), "b": Q("1", "m")} for i in range(201)]
        self.assertEqual(tiling.estimate(floor_case(surfaces=many))["reason"], "too_many_surfaces")

    def test_never_raises_on_malformed_requests(self):
        for req in (None, [], "x", 3, {"surfaces": "x"}, floor_case(surfaces=["x"]), floor_case(tile="x"),
                    floor_case(surfaces=[{"kind": "floor", "a": "4", "b": Q("3", "m")}]), floor_case(joint=[1]),
                    floor_case(surfaces=[{"kind": "floor", "a": Q("4", "m"), "b": Q("3", "m"), "openings": "door"}])):
            r = tiling.estimate(req); self.assertFalse(r["ok"], req); self.assertIn("reason", r)


class Plausibility(unittest.TestCase):
    def test_bands_warn_but_typed_input_is_computed(self):
        r = tiling.estimate(floor_case(waste_pct="30"))
        self.assertTrue(r["ok"]); self.assertEqual([w["rule_id"] for w in r["warnings"]], ["tiling.waste"])
        self.assertIn("not a standard", r["warnings"][0]["basis"])
        self.assertEqual(r["levels"]["regulatory"], "not_assessed"); self.assertEqual(r["levels"]["professional_approval"], "not_assessed")
        r = tiling.estimate(floor_case(tile={"a": Q("3", "mm"), "b": Q("300", "mm")}))     # 3 mm tile: likely a unit slip
        self.assertTrue(r["ok"]); self.assertIn("tiling.tile.side", [w["rule_id"] for w in r["warnings"]])


class IndependentValidator(unittest.TestCase):
    def test_tampered_results_are_caught(self):
        req = floor_case(); good = tiling.estimate(req)
        self.assertTrue(tiling.verify(req, good)["ok"])
        for key, bad in (("pieces", good["pieces"] - 1), ("pieces", good["pieces"] + 1), ("boxes", good["boxes"] + 1),
                         ("pieces_without_waste", good["pieces_without_waste"] - 1), ("net_area_m2", "12.0001"),
                         ("purchased_area_m2", "13.87")):
            t = copy.deepcopy(good); t[key] = bad
            self.assertFalse(tiling.verify(req, t)["ok"], key)

    def test_validator_does_not_reuse_the_engine_unit_table(self):
        src = (ROOT / "aurora_unified" / "tiling.py").read_text(encoding="utf-8")
        body = src.split("# ------------------------------------------------------------------ independent validator", 1)[1]
        self.assertNotIn("units.", body); self.assertNotIn("Decimal", body.split("def verify", 1)[1])

    def test_engine_abstains_when_validation_fails(self):
        orig = tiling.verify
        try:
            tiling.verify = lambda req, res: {"ok": False, "checks": [{"check": "forced", "ok": False}]}
            r = tiling.estimate(floor_case())
        finally:
            tiling.verify = orig
        self.assertFalse(r["ok"]); self.assertEqual(r["reason"], "validation_failed")


class ContractAndIsolation(unittest.TestCase):
    def setUp(self):
        self.c = json.loads((ROOT / "aurora_unified" / "contracts" / "tiling_area_estimate.v1.json").read_text(encoding="utf-8"))

    def test_contract_matches_module(self):
        self.assertEqual(self.c["capability"], tiling.CONTRACT); self.assertEqual(self.c["contract_version"], tiling.CONTRACT_VERSION)
        self.assertEqual(self.c["status"], "EXPERIMENTAL"); self.assertFalse(self.c["wired"])
        src = (ROOT / "aurora_unified" / "tiling.py").read_text(encoding="utf-8")
        used = set(re.findall(r'Abstain\("([a-z_]+)"', src)) | set(re.findall(r'_required\(req, "[a-z_]+", "([a-z_]+)"', src))
        self.assertEqual(used, set(self.c["output"]["abstention_reasons"]))
        self.assertEqual(set(self.c["input"]["required"]), {"surfaces", "tile", "joint", "waste_pct", "pieces_per_box", "layout"})

    def test_not_wired_anywhere(self):
        hits = []
        for p in list((ROOT / "server").rglob("*.py")) + list((ROOT / "aurora_unified").glob("*.py")):
            if p.name in ("tiling.py", "tiling_layout.py", "tiling_export.py", "construction_math.py"): continue   # engine modules (gen 2 reuses gen 1's parser; export and construction_math reuse its grammar/geometry)
            t = p.read_text(encoding="utf-8", errors="replace")
            if re.search(r"\bimport tiling(_layout)?\b|from tiling(_layout)?\b|tiling-(estimate|layout)|tiling(_layout)?\.(estimate|compute)", t): hits.append(str(p))
        self.assertEqual(hits, [])

    def test_output_has_no_float_and_is_json(self):
        r = tiling.estimate(floor_case())
        def walk(x):
            if isinstance(x, float): self.fail("float in output")
            if isinstance(x, dict): [walk(v) for v in x.values()]
            if isinstance(x, list): [walk(v) for v in x]
        walk(r); json.dumps(r)
        for p in r["inputs"]: self.assertIn(" = ", p["conversion"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
