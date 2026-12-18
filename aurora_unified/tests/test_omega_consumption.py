"""Coverings consumption (consumption.py): one generic engine, nothing built in. Hand-derived oracle values. Offline.
Run: python -B -m unittest discover -s tests -p 'test_omega_consumption.py'"""
import copy, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import p2_env  # noqa: F401
import consumption as cs
import omega_pipeline as op
import capability_catalog as cc
import knowledge
import measurement_rules as mr

L = lambda v, u="m": {"value": v, "unit": u}
DOC = {"kind": "document", "reference": "caderno de encargos, cláusula de medição (fixture de teste)"}
DS = {"kind": "manufacturer_datasheet", "reference": "FT produto 2025 p.2"}
ROOM = {"floor": {"unit": "m", "outline": [["0", "0"], ["4", "0"], ["4", "3"], ["0", "3"]]}, "height": L("2.5"),
        "openings": [{"id": "porta", "kind": "door", "width": L("90", "cm"), "height": L("2.1"), "count": 1},
                     {"id": "janelas", "kind": "window", "width": L("1.2"), "height": L("1"), "count": 2}]}
PAINT = {"id": "tinta", "target": "walls", "waste_pct": "5",
         "product": {"name": "tinta", "rate": {"value": "0.1", "unit": "l/m2"}, "coats": 2, "pack": {"size": "15", "unit": "l"}, "source": DS}}
SCREED = {"id": "betonilha", "target": "floor", "waste_pct": "0",
          "product": {"name": "betonilha", "rate": {"value": "2", "unit": "kg/m2/mm"}, "coats": 1, "thickness": L("40", "mm"), "pack": {"size": "25", "unit": "kg"}, "source": DS}}
SKIRT = {"id": "rodape", "target": "skirting", "waste_pct": "10",
         "product": {"name": "rodapé", "rate": {"value": "1", "unit": "m/m"}, "coats": 1, "pack": {"size": "2.4", "unit": "m"}, "source": DS}}


def req(**kw):
    return dict({"room": copy.deepcopy(ROOM), "room_source": {"kind": "plan", "reference": "planta folha 2"}, "deduction_rule": {"mode": "full", "source": DOC},
                 "layers": [copy.deepcopy(PAINT), copy.deepcopy(SCREED), copy.deepcopy(SKIRT)]}, **kw)


def layer(r, i): return {x["id"]: x for x in r["layers"]}[i]


class Oracle(unittest.TestCase):
    """Expected values derived by hand: walls 14 x 2.5 = 35; door 0.9 x 2.1 = 1.89; windows 2 x 1.2 x 1 = 2.4."""

    def test_paint_walls_full_deduction(self):
        r = cs.compute(req()); self.assertTrue(r["ok"], r); p = layer(r, "tinta")
        # 35 - 4.29 = 30.71; x 0.1 x 2 = 6.142; x 1.05 = 6.4491 L -> 1 x 15 L
        self.assertEqual((p["target_quantity"], p["base_quantity"], p["with_waste"], p["packs"], p["order_quantity"]),
                         ("30.710000", "6.142000", "6.449100", 1, "15.000000"))
        self.assertTrue(r["validation"]["passed"])

    def test_screed_per_mm_and_skirting(self):
        r = cs.compute(req())
        s = layer(r, "betonilha")   # 12 m2 x 2 kg/m2/mm x 40 mm = 960 kg -> ceil(38.4) = 39 bags
        self.assertEqual((s["with_waste"], s["packs"], s["order_quantity"], s["thickness_mm"]), ("960.000000", 39, "975.000000", "40.000000"))
        k = layer(r, "rodape")      # 14 - 0.9 = 13.1 m x 1.10 = 14.41 m -> ceil(6.004..) = 7 x 2.4 m
        self.assertEqual((k["target_quantity"], k["with_waste"], k["packs"]), ("13.100000", "14.410000", 7))

    def test_deduction_rules_are_explicit_and_distinct(self):
        none = layer(cs.compute(req(deduction_rule="none")), "tinta")
        self.assertEqual((none["target_quantity"], none["deduction"]["deducted_m2"]), ("35.000000", "0.000000"))
        # threshold 1.5 m2 on UNIT area, exclusive, whole: door 1.89 deducted, each window 1.2 not
        rule = {"mode": "threshold", "threshold_m2": "1.5", "comparison": "gt", "basis": "per_opening", "deduct": "whole", "source": DOC}
        thr = layer(cs.compute(req(deduction_rule=rule)), "tinta")
        self.assertEqual((thr["target_quantity"], thr["deduction"]["deducted_m2"], thr["deduction"]["how"]), ("33.110000", "1.890000", "inline"))

    def test_packaging_exact_boundary(self):
        r = cs.compute(req(layers=[dict(copy.deepcopy(SCREED), product=dict(SCREED["product"], thickness=L("50", "mm")))]))
        s = layer(r, "betonilha")   # 12 x 2 x 50 = 1200 kg = 48 x 25 exactly: no extra bag
        self.assertEqual((s["with_waste"], s["packs"]), ("1200.000000", 48))

    def test_pricing_through_quote(self):
        r = cs.compute(req(pricing={"currency": "EUR", "lines": {"betonilha": {"unit_price": "4.5", "vat_pct": "23"}}}))
        self.assertEqual(r["quote"]["totals"], {"ht": "175.50", "vat": "40.37", "ttc": "215.87"})   # 39 x 4.5 = 175.5; x 0.23 = 40.365 -> 40.37

    def test_coverage_form_is_inverted_exactly(self):
        q = req(); q["layers"][0]["product"]["rate"] = {"value": "10", "unit": "m2/l"}    # 10 m2/L == 0.1 L/m2: same oracle
        p = layer(cs.compute(q), "tinta")
        self.assertEqual((p["with_waste"], p["packs"], p["declared_rate"]), ("6.449100", 1, {"value": "10.000000", "unit": "m2/l", "form": "coverage"}))
        q["layers"][0]["product"]["rate"]["value"] = "12"                                   # 1/12 L/m2 is not a finite decimal
        r = cs.compute(q); p = layer(r, "tinta")
        self.assertTrue(r["validation"]["passed"], r["validation"])                         # 30.71 x 2 / 12 x 1.05 = 5.374250
        self.assertEqual(p["with_waste"], "5.374250")
        q["layers"][0]["product"]["rate"] = {"value": "1.1", "unit": "m2/m2"}                # m2 per m2 (e.g. membrane with overlap) is consumption
        q["layers"][0]["product"]["pack"] = {"size": "50", "unit": "m2"}
        self.assertEqual(layer(cs.compute(q), "tinta")["declared_rate"]["form"], "consumption")

    def test_verify_recounts_deductions_independently(self):
        r = cs.compute(req())
        d = layer(r, "tinta")["deduction"]
        ops = [{"unit_area_m2": o["unit_area_m2"], "count": o["count"]} for o in r["room"]["openings"]]
        self.assertTrue(mr.verify_deduct(d["rule"], ops, d["deducted_m2"]))
        self.assertFalse(mr.verify_deduct(d["rule"], ops, "0.000000"))                    # as if openings had not been deducted
        self.assertFalse(mr.verify_deduct(dict(d["rule"], mode="none"), ops, d["deducted_m2"]))

    def test_evidence_is_the_weakest_input(self):
        r = cs.compute(req())
        self.assertEqual(layer(r, "betonilha")["evidence"]["result_basis"], "manufacturer_declared")   # plan + datasheet, no waste
        self.assertEqual(layer(r, "tinta")["evidence"]["result_basis"], "estimated")                  # unsourced waste is an estimate
        no_src = req(); no_src["layers"][1]["product"].pop("source")
        self.assertEqual(layer(cs.compute(no_src), "betonilha")["evidence"]["result_basis"], "unverified")
        self.assertEqual(cs.compute(req(room_source=None))["evidence_basis"], "unverified")


OPS = [{"id": "porta", "unit_area_m2": mr.F("1.89"), "count": 1}, {"id": "janelas", "unit_area_m2": mr.F("1.2"), "count": 2}]


def R(t, cmp, basis, ded): return {"mode": "threshold", "threshold_m2": t, "comparison": cmp, "basis": basis, "deduct": ded}


class RuleSemantics(unittest.TestCase):
    """Hand oracle: door 1.89 x1, windows 1.2 x2; total S = 4.29."""

    def test_inclusive_exclusive_per_opening_total_whole_excess(self):
        cases = [(R("1.2", "gt", "per_opening", "whole"), "1.89"), (R("1.2", "ge", "per_opening", "whole"), "4.29"),
                 (R("1.2", "ge", "per_opening", "excess"), "0.69"), (R("4.29", "gt", "total", "whole"), "0"),
                 (R("4.29", "ge", "total", "whole"), "4.29"), (R("4", "ge", "total", "excess"), "0.29")]
        for rule, exp in cases:
            d, _ = mr.deduct(mr.resolve(rule)["rule"], OPS)
            self.assertEqual(d, mr.F(exp), rule)

    def test_profiles_and_context(self):
        P = lambda i, **sc: {"id": i, "scope": dict({"methodology": "M-contrato"}, **sc), "rule": R("2", "gt", "per_opening", "whole"), "source": DOC}
        profs = [P("a", country="PT", work="pintura"), P("b", country="FR", work="pintura")]
        r = mr.resolve({"context": {"methodology": "M-contrato", "country": "PT", "work": "pintura"}}, profs)
        self.assertEqual((r["how"], r["profile_id"], r["evidence_class"]), ("context", "a", "observed"))
        def ab(spec, ps, reason):
            with self.assertRaises(mr.Abstain) as c: mr.resolve(spec, ps)
            self.assertEqual(c.exception.reason, reason)
        ab({"context": {"country": "PT", "work": "pintura"}}, profs, "missing_methodology")
        ab({"context": {"methodology": "M-contrato", "work": "pintura"}}, profs, "no_matching_profile")  # country not given: no match
        ab({"context": {"methodology": "M-contrato", "country": "PT", "work": "pintura"}}, profs + [P("geral")], "ambiguous_profile")  # specific + generic: never silently preferred
        ab({"context": {"methodology": "outra", "country": "PT"}}, profs, "no_matching_profile")
        ab({"profile": "z"}, profs, "unknown_profile")
        ab({"profile": "a"}, [dict(profs[0], source=None)], "invalid_profile")
        ab({"profile": "a"}, [profs[0], profs[0]], "invalid_profile")

    def test_declared_surface_with_its_own_rule(self):
        fac = {"id": "fachada_n", "kind": "area", "gross_m2": "50", "source": {"kind": "plan", "reference": "alçado norte"},
               "openings": [{"id": "j", "width": L("1.5"), "height": L("1.2"), "count": 2}]}
        lay = {"id": "reboco", "target": "surface:fachada_n", "waste_pct": "0",
               "product": {"name": "reboco", "rate": {"value": "1.5", "unit": "kg/m2/mm"}, "coats": 1, "thickness": L("10", "mm"), "pack": {"size": "25", "unit": "kg"}, "source": DS}}
        def run(cmp):
            q = {"surfaces": [dict(fac, deduction_rule=dict(R("1.8", cmp, "per_opening", "whole"), source=DOC))], "layers": [copy.deepcopy(lay)]}
            return cs.compute(q)
        gt, ge = run("gt"), run("ge")                       # unit 1.8 m2: exclusive keeps it, inclusive deducts 3.6
        self.assertEqual(layer(gt, "reboco")["target_quantity"], "50.000000")
        self.assertEqual((layer(ge, "reboco")["target_quantity"], layer(ge, "reboco")["with_waste"], layer(ge, "reboco")["packs"]), ("46.400000", "696.000000", 28))
        self.assertIsNone(ge["room"]); self.assertTrue(ge["validation"]["passed"])
        q = {"surfaces": [fac], "layers": [copy.deepcopy(lay)]}
        self.assertEqual(cs.compute(q)["reason"], "missing_deduction_rule")

    def test_rule_without_source_makes_the_deducted_quantity_unverified(self):
        r = cs.compute(req(deduction_rule={"mode": "full"}))
        self.assertEqual(layer(r, "tinta")["evidence"]["target"], "unverified")
        self.assertEqual(layer(r, "betonilha")["evidence"]["target"], "observed")           # floor has no deduction


class NoDefaults(unittest.TestCase):
    def abst(self, r, reason): self.assertFalse(r["ok"], r); self.assertEqual(r["reason"], reason)

    def test_nothing_is_assumed(self):
        def without(i, *path):
            q = req(); d = q["layers"][i]
            for k in path[:-1]: d = d[k]
            d.pop(path[-1]); return q
        self.abst(cs.compute(without(0, "product", "rate")), "missing_rate")            # ConstruPilot default 10 m2/L
        self.abst(cs.compute(without(0, "waste_pct")), "missing_waste")                 # ConstruPilot default 7 %
        self.abst(cs.compute(without(0, "product", "coats")), "missing_coats")
        self.abst(cs.compute(without(1, "product", "thickness")), "missing_thickness")
        self.abst(cs.compute(without(0, "product", "pack")), "missing_pack")
        q = req(); q.pop("deduction_rule"); self.abst(cs.compute(q), "missing_deduction_rule")   # ConstruPilot fixed door/window areas
        self.abst(cs.compute(req(deduction_rule="threshold")), "incomplete_deduction_rule")   # 0.1.0 form refused
        for k in ("comparison", "basis", "deduct", "threshold_m2"):
            rule = {"mode": "threshold", "threshold_m2": "1.5", "comparison": "gt", "basis": "per_opening", "deduct": "whole"}
            rule.pop(k); self.abst(cs.compute(req(deduction_rule=rule)), "incomplete_deduction_rule")

    def test_units_must_agree(self):
        q = req(); q["layers"][0]["product"]["pack"]["unit"] = "kg"; self.abst(cs.compute(q), "unit_mismatch")
        q = req(); q["layers"][2]["product"]["rate"]["unit"] = "m/m2"; self.abst(cs.compute(q), "unit_mismatch")   # per-m2 rate on a length
        q = req(); q["layers"][0]["product"]["rate"]["unit"] = "galões/sqft"; self.abst(cs.compute(q), "unit_unknown")

    def test_invalid_inputs(self):
        q = req(); q["layers"][0]["product"]["coats"] = 0; self.abst(cs.compute(q), "invalid_count")
        self.abst(cs.compute(req(layers=[])), "missing_layers")
        self.assertEqual(cs.compute(req(room={"floor": None}))["stage"], "room")
        q = req(); q["layers"][0]["waste_pct"] = "-3"; self.assertFalse(cs.compute(q)["ok"])

    def test_pricing_and_ids_are_strict(self):
        self.abst(cs.compute(req(pricing={"currency": "EUR", "lines": {"betonilla": {"unit_price": "4.5", "vat_pct": "23"}}})), "unknown_layer_id")
        q = req(); q["layers"][1]["id"] = "tinta"; self.abst(cs.compute(q), "duplicate_layer_id")

    def test_no_openings_needs_no_rule(self):
        q = req(); q["room"].pop("openings"); q.pop("deduction_rule")
        self.assertEqual(layer(cs.compute(q), "tinta")["target_quantity"], "35.000000")


class Integration(unittest.TestCase):
    def test_contract_catalogue_and_knowledge(self):
        c = cc.load()[cs.CONTRACT]
        self.assertEqual((c["contract_version"], c["family"], c["node"], c["risk_class"]), (cs.CONTRACT_VERSION, "Aurora Measure", "works.pintura", "measurement"))
        self.assertEqual(cc.maturity(c, {}, {})["level"], "EXPERIMENTAL")
        self.assertIn("kn.materials.declared_rate_consumption", knowledge.load())

    def test_pipeline_composite_is_exploratory(self):
        led = op.Ledger(tempfile.mkdtemp(prefix="omega-cons-"))
        k = {"id": "k1", "scopes": ["calc"], "models": [], "engines": [], "daily_requests": 0}
        r = op.run({"source": "construpilot", "capability": cs.CONTRACT, "input": req()}, k, "a1b2c3d4e5f6", led, licences={})
        self.assertEqual(r["result_class"], "exploratory", r.get("error")); self.assertFalse(r["downstream_allowed"])
        q = req(); q["layers"][0].pop("waste_pct")
        a = op.run({"capability": cs.CONTRACT, "input": q}, k, "a1b2c3d4e5f6", led, licences={})
        self.assertEqual(a["result_class"], "abstained"); self.assertIn("waste_pct", a["clarification"]["message"])


if __name__ == "__main__":
    unittest.main()
