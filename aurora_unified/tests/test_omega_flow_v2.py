"""ConstruPilot flow v2 (c360_flow_v2.py) over the SYNTHETIC plan fixture docs/construction-360/plans/fixtures/plan_analysis_mm.dxf.
Hand oracles: SALA 3.8 x 5.6 m, height 2.6 -> walls 18.8 x 2.6 = 48.88; door 0.8 (plan) x 2.0 (declared) = 1.6 > 1.5 deducted
-> 47.28; paint 47.28 x 2 / 10 x 1.05 = 9.9288 l -> 2 packs of 5 l. QUARTO 3.7 x 5.6: 18.6 x 2.6 = 48.36; window 1.2 x 1.0
= 1.2 -> net 47.16 (room.measurements deducts every opening; the threshold rule applies only in consumption). Formwork 8 x (4 x 0.3 x 3) = 28.8 m2. Quote: 2 packs x 20 EUR = 40.00 + VAT 23 % 9.20 = 49.20.
Run: python -B -m unittest discover -s tests -p 'test_omega_flow_v2.py'"""
import copy, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import p2_env  # noqa: F401
import c360_flow_v2 as fl
import omega_pipeline as op

T = (HERE.parent.parent / "docs" / "construction-360" / "plans" / "fixtures" / "plan_analysis_mm.dxf").read_text(encoding="utf-8")
L = lambda v, u="m": {"value": v, "unit": u}
DOC = {"kind": "document", "reference": "fixture"}
DS = {"kind": "manufacturer_datasheet", "reference": "ficha FICTÍCIA de teste"}
KEY = {"id": "k1", "scopes": ["calc"], "models": [], "engines": [], "daily_requests": 0}
ORG = "a1b2c3d4e5f6"
RULE = {"mode": "threshold", "threshold_m2": "1.5", "comparison": "gt", "basis": "per_opening", "deduct": "whole", "source": DOC}
PAINT = [{"id": "tinta", "target": "walls", "waste_pct": "5",
          "product": {"name": "tinta", "rate": {"value": "10", "unit": "m2/l"}, "coats": 2, "pack": {"size": "5", "unit": "l"}, "source": DS}}]
F4 = {"sides_along_a": 2, "sides_along_b": 2, "bottom": 0, "top": 0}
FLOW = {"project": {"reference": "planta fictícia (fixture sintética)", "dxf_text": T},
        "interpretation": {"layer_roles": {"A-MURO": "wall", "A-AREA": "room", "A-TEXTO": "label", "A-PORTA": "door", "A-JANELA": "window", "A-COTA": "dimension"},
                           "wall_thickness": {"min": L("50", "mm"), "max": L("400", "mm")}, "snap_tolerance": L("1", "mm")},
        "declared_source": {"kind": "user_measurement", "reference": "medição no local (fixture)"},
        "rooms": {}, "additional": [{"id": "pilares", "capability": "construction.formwork.contact_area",
                                     "input": {"elements": [{"id": "P", "a": L("0.3"), "b": L("0.3"), "h": L("3"), "count": 8, "formed": F4, "source": DOC}]}}]}


class FlowV2(unittest.TestCase):
    def setUp(self):
        self.led = op.Ledger(tempfile.mkdtemp(prefix="flow-v2-"))
        self.f = copy.deepcopy(FLOW)
        first = fl.run(self.f, self.led, KEY, ORG)
        self.assertEqual(first["status"], "awaiting_element_confirmation")
        self.el = first["elements"]
        rooms = {r["label"]: r["handle"] for r in self.el["rooms"]}
        ops = {o["role"]: o["handle"] for o in self.el["openings"]}
        self.f["rooms"] = {rooms["SALA"]: {"height": L("2.6"), "openings": [{"handle": ops["door"], "height": L("2.0")}], "layers": PAINT, "deduction_rule": RULE,
                                            "pricing": {"currency": "EUR", "lines": {"tinta": {"unit_price": "20", "vat_pct": "23"}}}},
                           rooms["QUARTO"]: {"height": L("2.6"), "openings": [{"handle": ops["window"], "height": L("1.0")}]}}
        self.ok = {"elements": {"digest": self.el["digest"], "by": "executor (synthetic case)", "acknowledged_dimension_issues": self.el["dimension_issues"]}}
        self.rooms = rooms

    def test_halts_until_every_dimension_issue_is_acknowledged(self):
        self.assertEqual(len(self.el["dimension_issues"]), 2)            # text contradiction + DIMLFAC display error in the fixture
        part = {"elements": dict(self.ok["elements"], acknowledged_dimension_issues=self.el["dimension_issues"][:1])}
        self.assertEqual(fl.run(self.f, self.led, KEY, ORG, part)["status"], "confirmation_rejected")
        self.assertEqual(fl.run(self.f, self.led, KEY, ORG, {"elements": dict(self.ok["elements"], digest="sha256:0")})["status"], "confirmation_rejected")

    def test_full_flow_measurements_quantities_and_additional_engine(self):
        t = fl.run(self.f, self.led, KEY, ORG, self.ok)
        self.assertEqual(t["status"], "completed_exploratory", t.get("clarification"))
        s = t["rooms"][self.rooms["SALA"]]
        self.assertEqual(s["measurements"]["walls_net_m2"], "47.280000")
        self.assertEqual((s["quantities"][0]["with_waste"], s["quantities"][0]["packs"]), ("9.928800", 2))
        self.assertEqual(t["quote"], [{"room": self.rooms["SALA"], "totals": {"ht": "40.00", "vat": "9.20", "ttc": "49.20"}}])   # 2 packs x 20 EUR, VAT 23 %
        self.assertIn("orcamento", [x["step"] for x in t["steps"]]); self.assertIn("precos_" + self.rooms["SALA"], [x["step"] for x in t["steps"]])
        self.assertEqual(t["rooms"][self.rooms["QUARTO"]]["measurements"]["walls_net_m2"], "47.160000")
        self.assertEqual(t["additional"][0]["result"]["total_contact_m2"], "28.800000")
        for st in t["steps"]:
            self.assertIn(st["kind"], fl.KINDS); self.assertIsNotNone(st["validation_state"])
        self.assertTrue(all(st["engine"] for st in t["steps"] if st["step"].startswith(("interpretacao", "medicoes", "quantidades"))))
        asg = [x for x in t["steps"] if x["step"] == "atribuicao_vaos_" + self.rooms["SALA"]][0]
        self.assertEqual((asg["kind"], asg["validation_state"]), ("manual", "declared_by_user"))
        self.assertEqual(asg["evidence"]["opening_handles"], [o["handle"] for o in self.f["rooms"][self.rooms["SALA"]]["openings"]])
        md = fl.report_md(t)
        self.assertIn("47.280000", md); self.assertIn("não é validação profissional", md)

    def test_opening_height_is_never_inferred(self):
        h = self.rooms["SALA"]; self.f["rooms"][h]["openings"][0].pop("height")
        self.assertEqual(fl.run(self.f, self.led, KEY, ORG, self.ok)["status"], "opening_without_declared_height")

    def test_proposal_accepted_gives_same_measurements_and_is_recorded_as_human(self):
        sala, quarto = self.rooms["SALA"], self.rooms["QUARTO"]
        door = self.f["rooms"][sala]["openings"][0]["handle"]; win = self.f["rooms"][quarto]["openings"][0]["handle"]
        self.f["rooms"][sala]["openings"] = "proposal"; self.f["rooms"][sala]["opening_heights"] = {door: L("2.0")}
        self.f["rooms"][quarto]["openings"] = "proposal"; self.f["rooms"][quarto]["opening_heights"] = {win: L("1.0")}
        t = fl.run(self.f, self.led, KEY, ORG, self.ok)
        self.assertEqual(t["status"], "completed_exploratory", t.get("clarification"))
        self.assertEqual(t["rooms"][sala]["measurements"]["walls_net_m2"], "47.280000")
        self.assertEqual(t["rooms"][quarto]["measurements"]["walls_net_m2"], "47.160000")
        st = [x for x in t["steps"] if x["step"] == "atribuicao_vaos_" + sala][0]
        self.assertEqual((st["kind"], st["validation_state"], st["evidence"]["opening_handles"]), ("human", "proposal_confirmed", [door]))
        self.f["rooms"][sala]["opening_heights"] = {}
        self.assertEqual(fl.run(self.f, self.led, KEY, ORG, self.ok)["status"], "opening_without_declared_height")

    def test_manual_assignment_is_compared_with_the_proposal(self):
        sala, quarto = self.rooms["SALA"], self.rooms["QUARTO"]
        door = self.f["rooms"][sala]["openings"][0]["handle"]; win = self.f["rooms"][quarto]["openings"][0]["handle"]
        self.f["rooms"][quarto]["openings"] = [{"handle": door, "height": L("2.0")}]
        t = fl.run(self.f, self.led, KEY, ORG, self.ok)
        st = {x["step"]: x for x in t["steps"]}
        self.assertEqual(st["atribuicao_vaos_" + sala]["evidence"]["agreement"], "matches_proposal")
        q = st["atribuicao_vaos_" + quarto]["evidence"]
        self.assertEqual((q["agreement"], q["only_declared"], q["only_proposed"]), ("manual_override", [door], [win]))

    def test_provenance_svg_links_every_measurement_to_drawing_handles(self):
        import xml.etree.ElementTree as ET
        import plan_provenance as pp
        t = fl.run(self.f, self.led, KEY, ORG, self.ok)
        root = ET.fromstring(pp.svg(t))
        ns = "{http://www.w3.org/2000/svg}"
        handles = {r["handle"] for r in t["elements"]["rooms"]} | {o["handle"] for o in t["elements"]["openings"]}
        meas = [e for e in root.iter(ns + "text") if e.get("data-kind") == "measurement"]
        expected = sum(1 for r in t["rooms"].values() for v in r["measurements"].values() if isinstance(v, (str, int)))
        self.assertEqual(len(meas), expected); self.assertGreater(expected, 0)
        for e in meas:
            srcs = e.get("data-sources").split(",")
            self.assertEqual(srcs[0], e.get("data-room")); self.assertTrue(set(srcs) <= handles, srcs)
            self.assertIn(t["rooms"][e.get("data-room")]["measurements"][e.get("data-quantity")], e.text)
        sala_m = [e for e in meas if e.get("data-room") == self.rooms["SALA"] and e.get("data-quantity") == "walls_net_m2"][0]
        self.assertEqual(sala_m.get("data-sources"), ",".join([self.rooms["SALA"], self.f["rooms"][self.rooms["SALA"]]["openings"][0]["handle"]]))
        self.assertEqual(len([e for e in root.iter(ns + "polygon") if e.get("data-kind") == "room-outline"]), len(t["elements"]["rooms"]))
        with self.assertRaises(ValueError): pp.svg({"elements": None})


if __name__ == "__main__":
    unittest.main()
