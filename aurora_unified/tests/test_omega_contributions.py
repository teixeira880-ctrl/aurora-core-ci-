"""Professional contributions -> profiles, tests, knowledge entries (contributions.py). FICTITIOUS examples from
docs/construction-360/contributions/examples. Run: python -B -m unittest discover -s tests -p 'test_omega_contributions.py'"""
import copy, json, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import p2_env  # noqa: F401
import contributions as co
import consumption
import omega_pipeline as op

EX = HERE.parent.parent / "docs" / "construction-360" / "contributions" / "examples"
ld = lambda n: json.loads((EX / n).read_text(encoding="utf-8"))
L = lambda v, u="m": {"value": v, "unit": u}


class Contributions(unittest.TestCase):
    def test_measurement_rule_becomes_a_profile_used_only_by_context(self):
        a = co.convert(ld("regra_medicao.json"))
        self.assertEqual((a["kind"], a["provenance"]["universal"]), ("measurement_profile", False))
        p = a["artefact"]
        room = {"floor": {"unit": "m", "outline": [["0", "0"], ["5", "0"], ["5", "4"], ["0", "4"]]}, "height": L("2.5"),
                "openings": [{"id": "porta", "kind": "door", "width": L("0.9"), "height": L("2.1"), "count": 1}, {"id": "jan", "kind": "window", "width": L("2"), "height": L("1.2"), "count": 1}]}
        lay = [{"id": "t", "target": "walls", "waste_pct": "0", "product": {"name": "t", "rate": {"value": "10", "unit": "m2/l"}, "coats": 1, "pack": {"size": "5", "unit": "l"},
                "source": {"kind": "manufacturer_datasheet", "reference": "x"}}}]
        base = {"room": room, "room_source": {"kind": "plan", "reference": "x"}, "layers": lay, "measurement_profiles": [p]}
        r = consumption.compute(dict(base, deduction_rule={"context": {"methodology": "pratica-exemplo-1", "specialty": "pintura", "country": "PT"}}))
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["layers"][0]["target_quantity"], "42.600000")   # 45 - window 2.4 (> 2 m2); door 1.89 kept
        q = consumption.compute(dict(base, deduction_rule={"context": {"methodology": "outra"}}))
        self.assertEqual(q["reason"], "no_matching_profile")                # never applied outside its methodology

    def test_frequent_error_is_caught_by_the_engine(self):
        a = co.convert(ld("erro_frequente.json"))
        led = op.Ledger(tempfile.mkdtemp(prefix="contrib-"))
        key = {"id": "k", "scopes": ["calc"], "models": [], "engines": [], "daily_requests": 0}
        ok, got = co.run_frequent_error(a["artefact"], lambda cap, inp: op.run({"capability": cap, "input": inp}, key, "a1b2c3d4e5f6", led, licences={}))
        self.assertTrue(ok, got)

    def test_pathology_is_unreviewed_non_binding_practice(self):
        a = co.convert(ld("patologia.json"))
        e = a["artefact"]
        self.assertEqual((e["knowledge_class"], e["validation_state"], e["binding"]), ("professional", "unreviewed", False))
        self.assertTrue(any("not a norm" in x for x in e["limitations"]))
        x = ld("patologia.json"); x["type"] = "experience"
        self.assertEqual(co.convert(x)["artefact"]["knowledge_class"], "practice")

    def test_real_case_requires_authorisation_anonymisation_and_another_validator(self):
        a = co.convert(ld("caso_real.json"))
        self.assertEqual((a["artefact"]["origin"], a["kind"]), ("real", "benchmark_case"))
        for mutate in (lambda b: b.pop("authorisation"), lambda b: b.update(anonymised=False), lambda b: b.update(validated_by="Contribuidor Exemplo")):
            c = ld("caso_real.json"); mutate(c["body"])
            with self.assertRaises(co.ContributionError): co.convert(c)

    def test_contributed_entry_reaches_expert_reviewed_only_with_two_other_reviewers(self):
        import knowledge_store as ks
        st = ks.Store(Path(tempfile.mkdtemp(prefix="contrib-store-")) / "k.sqlite3")
        blocked = st.add_contribution(co.convert(ld("patologia.json")))                                  # no agreement recorded
        with self.assertRaises(ks.StoreError): st.review(blocked["id"], "Revisor A", "approve")         # Phase IV: cannot be promoted
        self.assertEqual(st.review(blocked["id"], "Revisor A", "reject"), "rejected")                     # rejection still allowed
        c = dict(ld("patologia.json"), id="patologia-com-acordo", agreement={"reference": "ACORDO-FICTICIO-001", "version": "0.1", "signed_date": "2026-12-04"})
        conv = co.convert(c)
        self.assertEqual(conv["provenance"]["production_use"], "allowed only after agreement + legal review + expert review")
        self.assertIn("ACORDO-FICTICIO-001", conv["artefact"]["licence"])
        e = st.add_contribution(conv)
        with self.assertRaises(ks.StoreError): st.review(e["id"], "Contribuidor Exemplo", "approve")     # self-review refused
        self.assertEqual(st.review(e["id"], "Revisor A", "approve"), "single_source")
        self.assertEqual(st.review(e["id"], "Revisor A", "approve"), "single_source")                    # same reviewer twice counts once
        self.assertEqual(st.review(e["id"], "Revisor B", "approve"), "expert_reviewed")
        self.assertIn(e["id"], [x["id"] for x in st.search("patologia")["entries"]])
        with self.assertRaises(ks.StoreError): st.add_contribution(co.convert(ld("regra_medicao.json")))  # profiles are not knowledge entries
        st.close()

    def test_agreement_shape_is_checked_and_absence_is_explicit(self):
        conv = co.convert(ld("patologia.json"))
        self.assertEqual(conv["provenance"]["production_use"], "blocked: no recorded contribution agreement")
        self.assertIn("NO recorded agreement", conv["artefact"]["licence"])
        with self.assertRaises(co.ContributionError): co.convert(dict(ld("patologia.json"), agreement={"reference": "X"}))
        with self.assertRaises(co.ContributionError): co.convert(dict(ld("patologia.json"), agreement={"reference": "X", "version": "1", "signed_date": "4/12/2026"}))

    def test_never_a_norm(self):
        c = ld("patologia.json"); c["basis"] = "norm"
        with self.assertRaises(co.ContributionError): co.convert(c)


if __name__ == "__main__":
    unittest.main()
