"""Common math foundation (construction_math.py): room measurements and quote totals. Offline, exact."""
import sys, tempfile, unittest
from decimal import Decimal as D
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import construction_math as cm

L = lambda v, u="m": {"value": v, "unit": u}
ROOM = {"floor": {"unit": "m", "outline": [["0", "0"], ["4", "0"], ["4", "3"], ["0", "3"]]}, "height": L("2.5"),
        "openings": [{"id": "porta", "kind": "door", "width": L("90", "cm"), "height": L("2.1"), "count": 1},
                     {"id": "janelas", "kind": "window", "width": L("1.2"), "height": L("1"), "count": 2}]}


def line(**kw): return dict({"id": "x", "quantity": "1", "unit": "m2", "price_unit": "m2", "unit_price": "10", "vat_pct": "20"}, **kw)


class Room(unittest.TestCase):
    def test_rectangle_hand_checked(self):
        r = cm.room(ROOM); self.assertTrue(r["ok"], r); q = r["quantities"]
        self.assertEqual((q["floor_area_m2"], q["perimeter_m"], q["walls_gross_m2"], q["openings_area_m2"], q["walls_net_m2"], q["volume_m3"], q["skirting_m"]),
                         ("12.000000", "14.000000", "35.000000", "4.290000", "30.710000", "30.000000", "13.100000"))
        self.assertFalse(r["perimeter_rounded"]); self.assertTrue(r["validation"]["passed"])

    def test_l_shape_and_diagonal_edge(self):
        r = cm.room({"floor": {"unit": "m", "outline": [["0", "0"], ["5", "0"], ["5", "2"], ["3", "2"], ["3", "4"], ["0", "4"]]}, "height": L("2.5")})
        self.assertEqual(r["quantities"]["floor_area_m2"], "16.000000"); self.assertEqual(r["quantities"]["perimeter_m"], "18.000000")
        t = cm.room({"floor": {"unit": "m", "outline": [["0", "0"], ["3", "0"], ["0", "4"]]}, "height": L("2")})
        self.assertEqual(t["quantities"]["perimeter_m"], "12.000000"); self.assertTrue(t["perimeter_rounded"])   # 3-4-5 via sqrt

    def test_refusals_never_guess(self):
        cases = [({"openings": [dict(ROOM["openings"][0], count=0)]}, "invalid_count"),            # ConstruPilot coerces 0 -> 1
                 ({"openings": [dict(ROOM["openings"][0], count="")]}, "invalid_count"),
                 ({"height": {"value": "2.5"}}, "unit_missing"),
                 ({"height": None}, "missing_height"),
                 ({"openings": [dict(ROOM["openings"][0], kind=None)]}, "missing_kind"),
                 ({"openings": [dict(ROOM["openings"][0], width=L("2"), count=8)]}, "doors_exceed_perimeter"),   # skirting would go negative
                 ({"openings": [dict(ROOM["openings"][1], height=L("3"))]}, "opening_taller_than_wall"),
                 ({"floor": {"unit": "m", "outline": [["0", "0"], ["4", "3"], ["4", "0"], ["0", "3"]]}}, "self_intersecting"),
                 ({"floor": {"unit": "px", "outline": [["0", "0"], ["4", "0"], ["4", "3"]]}}, "unit_unknown")]
        for patch, why in cases:
            with self.subTest(why=why):
                r = cm.room(dict(ROOM, **patch)); self.assertFalse(r["ok"]); self.assertEqual(r["reason"], why, r)

    def test_float_refused(self):
        r = cm.room(dict(ROOM, height={"value": 2.5, "unit": "m"})); self.assertEqual(r["reason"], "invalid_number")


class Quote(unittest.TestCase):
    def test_hand_checked_rounding_once_and_vat_per_rate(self):
        r = cm.quote({"currency": "EUR", "lines": [line(id="a", quantity="12.5", unit_price="18.333"),
                                                   line(id="b", quantity="3", unit="u", price_unit="u", unit_price="0.335", vat_pct="10")]})
        self.assertTrue(r["ok"], r)
        self.assertEqual([l["ht"] for l in r["lines"]], ["229.16", "1.01"])           # 229.1625 and 1.005, half-up, once
        self.assertEqual(r["totals"], {"ht": "230.17", "vat": "45.93", "ttc": "276.10"})
        self.assertEqual(D(r["totals"]["ht"]) + D(r["totals"]["vat"]), D(r["totals"]["ttc"]))

    def test_ttc_identity_where_separate_rounding_breaks_it(self):
        # ht = 0.05 at 10 %: round(ht*1.1) = 0.06 but ht + round(vat) = 0.05 + 0.01 = 0.06; try many to find no drift
        for cents in range(1, 400):
            r = cm.quote({"currency": "EUR", "lines": [line(unit_price="%d.%02d" % divmod(cents, 100), vat_pct="23")]})
            t = r["totals"]; self.assertEqual(D(t["ht"]) + D(t["vat"]), D(t["ttc"]))

    def test_refusals(self):
        cases = [({"lines": [line(unit="m", price_unit="ml")]}, "unit_mismatch"),
                 ({"lines": [line(vat_pct="0.2"), line(vat_pct="120")]}, "out_of_bounds"),
                 ({"lines": [{k: v for k, v in line().items() if k != "vat_pct"}]}, "missing_vat"),
                 ({"lines": [line(unit_price=9.99)]}, "invalid_number"),
                 ({"lines": [line(quantity="-1")]}, "invalid_number"),
                 ({"lines": [line()], "currency": ""}, "missing_currency")]
        for body, why in cases:
            with self.subTest(why=why):
                r = cm.quote(dict({"currency": "EUR"}, **body)); self.assertFalse(r["ok"]); self.assertEqual(r["reason"], why, r)


class ThroughThePipeline(unittest.TestCase):
    def test_room_runs_through_the_nine_steps_as_exploratory(self):
        import p2_env  # noqa: F401
        import omega_pipeline as op
        led = op.Ledger(tempfile.mkdtemp(prefix="omega-"))
        r = op.run({"source": "construpilot", "capability": "construction.room.measurements", "input": ROOM},
                   {"id": "k", "scopes": ["calc"], "daily_requests": 0}, "abcdef123456", led, licences={})
        self.assertEqual(r["result_class"], "exploratory", r); self.assertFalse(r["downstream_allowed"])
        self.assertEqual(led.executions("abcdef123456")[0]["competence"], "areas")


if __name__ == "__main__":
    unittest.main()
