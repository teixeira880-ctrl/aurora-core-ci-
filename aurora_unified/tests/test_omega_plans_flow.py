"""DXF room outline (plans_dxf.py) and the end-to-end flow (c360_flow.py). SYNTHETIC fixtures written by ezdxf
(docs/construction-360/plans/make_fixtures.py). ezdxf is a test-only oracle: those checks skip when it is not installed.
Run: python -B -m unittest discover -s tests -p 'test_omega_plans_flow.py'"""
import copy, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import p2_env  # noqa: F401
import plans_dxf as pd
import c360_flow as flow
import omega_pipeline as op

FIX = HERE.parent.parent / "docs" / "construction-360" / "plans" / "fixtures"
L = lambda v, u="m": {"value": v, "unit": u}
DOC = {"kind": "document", "reference": "caderno de encargos (fixture)"}
DS = {"kind": "manufacturer_datasheet", "reference": "FT fixture"}
KEY = {"id": "k1", "scopes": ["calc"], "models": [], "engines": [], "daily_requests": 0}
ORG = "a1b2c3d4e5f6"


def text(name): return (FIX / name).read_text(encoding="utf-8")


class Dxf(unittest.TestCase):
    def test_outlines_in_metres_with_evidence(self):
        r = pd.compute({"dxf_text": text("apartment_mm.dxf"), "selection": {"layer": "A-SALA"}, "reference": "fixture"})
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["floor"]["outline"], [["1.000000", "2.000000"], ["6.000000", "2.000000"], ["6.000000", "6.000000"], ["1.000000", "6.000000"]])
        ev = r["evidence"]
        self.assertEqual((ev["insunits"], ev["drawing_unit"], ev["interpretation"], ev["outline_rounded_to_micrometre"]), (4, "mm", "manual_selection", False))
        self.assertEqual(ev["raw_vertices"][1], ["6000", "2000"]); self.assertEqual(len(ev["file_sha256"]), 64)
        q = pd.compute({"dxf_text": text("apartment_mm.dxf"), "selection": {"layer": "A-QUARTO"}})
        self.assertEqual(len(q["floor"]["outline"]), 6)                       # L-shape: 3.5 x 2 + 2 x 2 = 11 m2 (checked below via room)

    def test_never_guesses(self):
        for name, sel, reason in (("no_units.dxf", {"layer": "A-SALA"}, "missing_units"), ("inches.dxf", {"layer": "A-SALA"}, "unit_unsupported"),
                                  ("bulge_m.dxf", {"layer": "A-SALA"}, "arc_segments"), ("two_candidates_m.dxf", {"layer": "A-SALA"}, "ambiguous_selection"),
                                  ("block_insert_m.dxf", {"layer": "A-SALA"}, "blocks_not_expanded"), ("apartment_mm.dxf", {"layer": "NOPE"}, "no_candidate"),
                                  ("apartment_mm.dxf", None, "missing_selection")):
            r = pd.compute({"dxf_text": text(name), "selection": sel})
            self.assertEqual((r["ok"], r["reason"]), (False, reason), name)
        self.assertEqual(pd.compute({"dxf_text": "PK\x03\x04binary", "selection": {"layer": "A"}})["reason"], "invalid_dxf")

    def test_handle_resolves_ambiguity(self):
        t = text("two_candidates_m.dxf")
        hs = [e["handle"] for e in pd.parse(t)["entities"] if e["type"] == "LWPOLYLINE"]
        r = pd.compute({"dxf_text": t, "selection": {"layer": "A-SALA", "handle": hs[1]}})
        self.assertEqual(r["floor"]["outline"][0], ["10.000000", "0.000000"])

    def test_against_ezdxf_oracle(self):
        try: import ezdxf
        except ImportError: self.skipTest("ezdxf (test-only oracle) not installed")
        doc = ezdxf.readfile(str(FIX / "apartment_mm.dxf"))
        for layer in ("A-SALA", "A-QUARTO"):
            e = [x for x in doc.modelspace().query("LWPOLYLINE") if x.dxf.layer == layer][0]
            ours = pd.compute({"dxf_text": text("apartment_mm.dxf"), "selection": {"layer": layer}})
            self.assertEqual(ours["evidence"]["handle"], e.dxf.handle)
            self.assertEqual([[float(x) for x in v] for v in ours["evidence"]["raw_vertices"]], [[p[0], p[1]] for p in e.get_points("xy")])
            self.assertEqual(doc.header["$INSUNITS"], ours["evidence"]["insunits"])


FLOW = {"project": {"reference": "apartamento fictício, folha A-01 (fixture sintética)", "dxf_text": None},
        "selection": {"layer": "A-SALA"},
        "declared": {"height": L("2.6"), "source": {"kind": "user_measurement", "reference": "medição no local (fixture)"},
                     "openings": [{"id": "porta", "kind": "door", "width": L("0.9"), "height": L("2.1"), "count": 1},
                                  {"id": "janela", "kind": "window", "width": L("1.2"), "height": L("1.2"), "count": 1}]},
        "deduction_rule": {"mode": "threshold", "threshold_m2": "1.5", "comparison": "gt", "basis": "per_opening", "deduct": "whole", "source": DOC},
        "layers": [{"id": "tinta_paredes", "target": "walls", "waste_pct": "5",
                    "product": {"name": "tinta paredes", "rate": {"value": "10", "unit": "m2/l"}, "coats": 2, "pack": {"size": "15", "unit": "l"}, "source": DS}},
                   {"id": "tinta_teto", "target": "ceiling", "waste_pct": "5",
                    "product": {"name": "tinta teto", "rate": {"value": "10", "unit": "m2/l"}, "coats": 2, "pack": {"size": "5", "unit": "l"}, "source": DS}},
                   {"id": "rodape", "target": "skirting", "waste_pct": "10",
                    "product": {"name": "rodapé", "rate": {"value": "1", "unit": "m/m"}, "coats": 1, "pack": {"size": "2.4", "unit": "m"}, "source": DS}}],
        "pricing": {"currency": "EUR", "lines": {"tinta_paredes": {"unit_price": "65", "vat_pct": "23"}, "tinta_teto": {"unit_price": "28", "vat_pct": "23"},
                                                 "rodape": {"unit_price": "4.50", "vat_pct": "23"}}}}


def flow_input():
    f = copy.deepcopy(FLOW); f["project"]["dxf_text"] = text("apartment_mm.dxf"); return f


class Flow(unittest.TestCase):
    def setUp(self): self.led = op.Ledger(tempfile.mkdtemp(prefix="c360-flow-"))

    def test_halts_for_human_confirmation_then_completes(self):
        t = flow.run(flow_input(), self.led, KEY, ORG)
        self.assertEqual(t["status"], "awaiting_geometry_confirmation")
        self.assertNotIn("quantities", t)
        bad = flow.run(flow_input(), self.led, KEY, ORG, {"geometry": {"digest": "sha256:0", "by": "x"}})
        self.assertEqual(bad["status"], "confirmation_rejected")
        anon = flow.run(flow_input(), self.led, KEY, ORG, {"geometry": {"digest": t["geometry"]["digest"]}})
        self.assertEqual(anon["status"], "confirmation_rejected")
        ok = flow.run(flow_input(), self.led, KEY, ORG, {"geometry": {"digest": t["geometry"]["digest"], "by": "executor (synthetic case)", "role": "test"}})
        self.assertEqual(ok["status"], "completed_exploratory", ok.get("clarification"))
        # hand oracle: 5 x 4 m, h 2.6: gross 46.8; door 1.89 > 1.5 deducted, window 1.44 kept -> 44.91
        # walls 44.91 x 2 / 10 x 1.05 = 9.4311 L -> 1 x 15 L; ceiling 20 x 2 / 10 x 1.05 = 4.2 L -> 1 x 5 L
        # skirting 18 - 0.9 = 17.1 x 1.1 = 18.81 m -> 8 x 2.4 m; HT 65 + 28 + 8 x 4.5 = 129.00; VAT 23 % = 29.67; TTC 158.67
        q = {x["id"]: x for x in ok["quantities"]}
        self.assertEqual((q["tinta_paredes"]["target_quantity"], q["tinta_paredes"]["with_waste"], q["tinta_paredes"]["packs"]), ("44.910000", "9.431100", 1))
        self.assertEqual((q["tinta_teto"]["with_waste"], q["tinta_teto"]["packs"], q["rodape"]["with_waste"], q["rodape"]["packs"]), ("4.200000", 1, "18.810000", 8))
        self.assertEqual(ok["quote"], {"ht": "129.00", "vat": "29.67", "ttc": "158.67"})
        self.assertEqual(ok["summary"]["human"], ["confirmacao_geometria"])
        self.assertIn("selecao", ok["summary"]["manual"]); self.assertIn("geometria", ok["summary"]["automatic"])
        v = ok["steps"][-1]; self.assertTrue(v["engine_checks_passed"]); self.assertFalse(v["downstream_allowed"])

    def test_stops_with_clarification_on_bad_drawing(self):
        f = flow_input(); f["project"]["dxf_text"] = text("no_units.dxf")
        t = flow.run(f, self.led, KEY, ORG)
        self.assertEqual((t["status"], t["clarification"]["reason"]), ("stopped_at_geometry", "missing_units"))


if __name__ == "__main__":
    unittest.main()
