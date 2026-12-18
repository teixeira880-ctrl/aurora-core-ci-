"""C360 benchmark seed and ConstruPilot matrix integrity. Offline.
Run: python -B -m unittest discover -s tests -p 'test_omega_c360_benchmark.py'"""
import json, sys, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import p2_env  # noqa: F401
import c360_benchmark as bench
import capability_catalog as cc
import registry

DOCS = HERE.parent.parent / "docs" / "construction-360"


class Benchmark(unittest.TestCase):
    def test_every_case_passes_through_the_pipeline(self):
        r = bench.run()
        self.assertEqual(r["passed"], r["cases"], [x for x in r["rows"] if not x["passed"]])
        self.assertEqual(r["by_origin"]["real"], 0)                       # no professionally validated real case exists yet
        self.assertGreaterEqual(sum(1 for x in r["rows"] if x["type"].startswith(("abstention", "unit_trap", "refusal"))), 4)

    def test_cases_have_derivations_and_are_evaluation_only(self):
        d = json.loads(bench.CASES.read_text(encoding="utf-8"))
        self.assertEqual(d["split"], "evaluation")
        for c in d["cases"]: self.assertTrue(c["derivation"].strip(), c["id"]); self.assertIn(c.get("origin"), ("synthetic", "real"), c["id"])
        ids = [c["id"] for c in d["cases"]]; self.assertEqual(len(ids), len(set(ids)))


class BenchmarkP3(unittest.TestCase):
    P3 = bench.CASES.parent / "cases.p3.json"

    def test_phase3_cases_pass_and_stay_synthetic(self):
        r = bench.run(self.P3)
        self.assertEqual(r["passed"], r["cases"], [x for x in r["rows"] if not x["passed"]])
        self.assertEqual((r["by_origin"]["real"], r["cases"]), (0, 28))
        for t in ("earthworks", "formwork", "rebar", "services_networks", "openings_joinery", "plan_analysis", "contradictory_data",
                  "design_error", "incomplete_document", "insulation_boards", "waterproofing", "mortars_renders", "complex_geometry", "ambiguous_units",
                  "ceilings", "floors", "drywall_boards", "facades", "budget", "fill", "ducts", "glass"):
            self.assertIn(t, r["by_type"], t)

    def test_phase3_ids_disjoint_and_derived(self):
        a = {c["id"] for c in json.loads(bench.CASES.read_text(encoding="utf-8"))["cases"]}
        b = json.loads(self.P3.read_text(encoding="utf-8"))["cases"]
        self.assertFalse(a & {c["id"] for c in b})
        for c in b: self.assertTrue(c["derivation"].strip(), c["id"])


class Matrix(unittest.TestCase):
    def test_every_engine_resolves_or_is_marked_missing(self):
        m = json.loads((DOCS / "construpilot_matrix.json").read_text(encoding="utf-8"))
        known = set(cc.load()) | {row[0] for row in registry.SPEC}
        comps = cc.competences()["competences"]; contracts = cc.load()
        self.assertEqual(m["need_basis"], "inferred_from_code")
        for r in m["rows"]:
            for col in m["columns"]: self.assertIn(col, r, (r["feature"], col))
            if r["existing_engine"]: self.assertIn(r["existing_engine"], known, r["feature"])
            else: self.assertEqual(r["state"], "missing", r["feature"]); self.assertTrue(r["needed_engine"])
            if r["competence"]: self.assertIn(r["competence"], comps, r["feature"])
            self.assertNotIn("COMMERCIAL", r["state"])
            if r["existing_engine"] in contracts: self.assertEqual(r["risk"], contracts[r["existing_engine"]]["risk_class"], r["feature"])


if __name__ == "__main__":
    unittest.main()
