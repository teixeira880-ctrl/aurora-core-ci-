"""Construction 360 foundation: taxonomy, families, risk classes, knowledge rules, evidence vocabulary, risk gate. Offline."""
import copy, json, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import p2_env  # noqa: F401
import aua_defs, capability_catalog as cc, evidence, knowledge, model_registry as mr, omega_pipeline as op

OWNER_DOMAINS = {"terrain", "architecture", "structures", "building_services", "works", "materials", "measurement_economics",
                 "site_management", "inspection_quality", "regulation", "lifecycle", "digital"}


class Taxonomy(unittest.TestCase):
    def test_owner_domains_present_and_extras_marked(self):
        t = cc.taxonomy()
        ids = {d["id"] for d in t["domains"]}
        self.assertTrue(OWNER_DOMAINS <= ids)
        for d in t["domains"]: self.assertEqual(d["added_by_executor"], d["id"] not in OWNER_DOMAINS, d["id"])

    def test_every_family_used_is_shared_with_models(self):
        fams = {d["family"] for d in cc.taxonomy()["domains"]} | {d["family"] for d in cc.competences()["competences"].values()}
        fams |= {m["aurora_identity"]["family"] for m in mr.load().values()}
        self.assertTrue(fams <= set(aua_defs.FAMILIES))

    def test_contract_risk_may_only_raise_the_domain_default(self):
        c = dict(json.loads((cc.CONTRACTS / "construction_room_measurements.v0.json").read_text()), node="structures.lajes")
        with self.assertRaises(cc.ContractError): cc.validate(c)          # structures default is professional_design
        cc.validate(dict(c, risk_class="professional_design"))
        with self.assertRaises(cc.ContractError): cc.validate(dict(c, node="structures.nope", risk_class="professional_design"))

    def test_every_shipped_contract_tagged(self):
        for cid, c in cc.load().items():
            self.assertIn(c["family"], aua_defs.FAMILIES); self.assertIn(c["risk_class"], aua_defs.RISK_CLASSES); self.assertIn(c["node"], cc.taxonomy_nodes())


class Knowledge(unittest.TestCase):
    def setUp(self): self.good = copy.deepcopy(knowledge.load()["kn.measurement_economics.polygon_area"])

    def bad(self, **patch):
        with self.assertRaises(knowledge.KnowledgeError, msg=patch): knowledge.validate(dict(copy.deepcopy(self.good), **patch))

    def test_seed_loads_and_is_internal_only(self):
        es = knowledge.load()
        self.assertTrue(es); self.assertTrue(all(e["knowledge_class"] == "internal_method" and e["binding"] is False for e in es.values()))

    def test_opinion_never_binding(self):
        for k in ("professional", "practice", "estimated", "manufacturer", "scientific"):
            self.bad(knowledge_class=k, binding=True, contributor={"id": "p1", "role": "pedreiro"})

    def test_regulatory_needs_jurisdiction_version_dates_and_metadata_only(self):
        reg = dict(self.good, knowledge_class="regulatory", jurisdiction="PT", valid_from="2020-01-01", binding=True,
                   source={"authority": "standard_body", "reference": "norma X (metadados)", "text_reproduced": False})
        knowledge.validate(reg)
        self.bad(**dict(reg, jurisdiction="none"))
        self.bad(**dict(reg, valid_from=""))
        self.bad(**dict(reg, source={"authority": "standard_body", "reference": "norma X"}))          # text_reproduced not false
        self.bad(**dict(reg, source={"authority": "professional", "reference": "opinião"}))

    def test_professional_knowledge_needs_two_independent_reviews(self):
        pro = dict(self.good, knowledge_class="professional", source={"authority": "professional", "reference": "entrevista 2026-12-04"},
                   contributor={"id": "p1", "role": "encarregado"}, validation_state="expert_reviewed",
                   reviews=[{"reviewer": "p1", "verdict": "agree"}, {"reviewer": "p2", "verdict": "agree"}])
        self.bad(**pro)                                                                               # self-review does not count
        knowledge.validate(dict(pro, reviews=pro["reviews"] + [{"reviewer": "p3", "verdict": "agree"}]))
        self.bad(**dict(pro, validation_state="single_source", universal=True))
        self.bad(**dict(pro, contributor=None))


class Evidence(unittest.TestCase):
    def test_output_inherits_weakest_input(self):
        self.assertEqual(evidence.weakest(["observed", "manufacturer_declared"]), "manufacturer_declared")
        self.assertEqual(evidence.weakest(["observed", "estimated", "manufacturer_declared"]), "estimated")
        self.assertEqual(evidence.weakest([]), "unverified"); self.assertEqual(evidence.weakest(["made_up"]), "unverified")
        self.assertEqual(evidence.value_class({"kind": "manufacturer_datasheet"}), "unverified")      # no reference
        self.assertEqual(evidence.value_class({"kind": "manufacturer_datasheet", "reference": "FT 2025"}), "manufacturer_declared")

    def test_one_result_vocabulary(self):
        self.assertIs(op.CLASSES, evidence.RESULT_CLASSES)
        self.assertEqual([c for c in evidence.RESULT_CLASSES if evidence.downstream_allowed(c)], ["authorised"])


class RiskGate(unittest.TestCase):
    """A fixture contract above 'measurement' is never authorised without a recorded professional review."""
    def test_review_required_above_measurement(self):
        src = cc.CONTRACTS
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            for p in src.glob("*.json"): (d / p.name).write_text(p.read_text(encoding="utf-8"), encoding="utf-8")
            c = json.loads((d / "construction_room_measurements.v0.json").read_text())
            c.update(status="VALIDATED", risk_class="technical_calculation", wired=True)
            (d / "construction_room_measurements.v0.json").write_text(json.dumps(c))
            led = op.Ledger(tempfile.mkdtemp())
            led.record_validation(c["capability"], c["contract_version"], "abc", "fixture", ["t"], True, True, "test")
            body = {"capability": c["capability"], "input": {"floor": {"unit": "m", "outline": [["0", "0"], ["2", "0"], ["2", "2"]]}, "height": {"value": "2.5", "unit": "m"}}}
            appr = {c["capability"]: {"document": "DOC-FIXTURE"}}
            run = lambda: op.run(body, {"id": "k", "scopes": ["calc"]}, "abcdef000000", led, licences={}, approvals=appr, contracts=d)
            r = run(); self.assertEqual(r["maturity"]["level"], "COMMERCIAL"); self.assertEqual(r["result_class"], "exploratory")
            self.assertTrue(r["professional_review_required"]); self.assertFalse(r["professional_review_recorded"]); self.assertFalse(r["downstream_allowed"])
            with self.assertRaises(ValueError): led.record_review(c["capability"], c["contract_version"], "Eng. X", "", "DOC", "scope")
            led.record_review(c["capability"], c["contract_version"], "Eng. X", "engenheiro civil (ordem profissional)", "PARECER-1", "fórmulas e limites")
            r = run(); self.assertEqual(r["result_class"], "authorised"); self.assertTrue(r["downstream_allowed"])

    def test_measurement_risk_needs_no_review_but_still_needs_validation(self):
        led = op.Ledger(tempfile.mkdtemp())
        body = {"capability": "construction.room.measurements", "input": {"floor": {"unit": "m", "outline": [["0", "0"], ["2", "0"], ["2", "2"]]}, "height": {"value": "2.5", "unit": "m"}}}
        r = op.run(body, {"id": "k", "scopes": ["calc"]}, "abcdef000000", led, licences={})
        self.assertEqual((r["result_class"], r["professional_review_required"]), ("exploratory", False))


if __name__ == "__main__":
    unittest.main()
