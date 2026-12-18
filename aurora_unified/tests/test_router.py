"""Model Router: classifier, route table and key policy. No model inference here."""
import json, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import router  # noqa: E402

ALL = lambda m: True


class Classify(unittest.TestCase):
    def test_categories_pt_and_en(self):
        cases = {
            "code": ["Como corrijo este erro em Python?\nTraceback (most recent call last):", "```js\nconst x = 1\n```", "Escreve uma função python que ordena uma lista",
                     "Write a SQL query: select name from users", "o meu script bash não corre"],
            "math": ["Quanto é 17 * 23?", "Se 3 operários fazem uma parede em 6 horas, quantas horas levam 2 operários?", "Calcula 15% de 240 €",
                     "A train travels 60 km in 1.5 hours. How many km per hour?"],
            "knowledge": ["O que é a fotossíntese?", "Who was the first president of Portugal?", "Explica a teoria da relatividade",
                          "Which gas do plants absorb?\nA. Oxygen\nB. Carbon dioxide\nC. Nitrogen\nD. Helium"],
            "chat": ["Olá, tudo bem?", "Obrigado pela ajuda!", "Escreve um poema sobre o mar"],
        }
        for cat, texts in cases.items():
            for t in texts: self.assertEqual(router.classify(t)[0], cat, t)

    def test_code_wins_over_numbers(self):
        self.assertEqual(router.classify("def f(x): return x * 2 + 3  # porque dá 7?")[0], "code")


class Choose(unittest.TestCase):
    TABLE = {"version": "t1", "default": ["aurora-pro", "aurora-fast"],
             "routes": {"knowledge": {"models": ["aurora-fast", "aurora-pro"], "basis": "measured"}}}

    def test_default_without_evidence(self):
        m, d = router.choose("Olá", ALL, router.DEFAULT)
        self.assertEqual(m, "aurora-pro"); self.assertIn("no measured evidence", d["basis"])

    def test_route_table_used_with_its_basis(self):
        m, d = router.choose("O que é a fotossíntese?", ALL, self.TABLE)
        self.assertEqual((m, d["category"], d["basis"], d["table"]), ("aurora-fast", "knowledge", "measured", "t1"))

    def test_policy_filters_and_is_recorded(self):
        m, d = router.choose("Olá", lambda x: x == "aurora-fast", self.TABLE)
        self.assertEqual(m, "aurora-fast"); self.assertEqual(d["policy_skipped"], ["aurora-pro"])

    def test_refuses_when_no_routable_model_is_allowed(self):
        m, d = router.choose("Olá", lambda x: x == "aurora-embed-m3", self.TABLE)
        self.assertIsNone(m); self.assertIn("refused", d)

    def test_outside_route_but_allowed(self):
        tab = {"version": "t2", "default": ["aurora-pro"], "routes": {"code": {"models": ["aurora-pro"]}, "chat": {"models": ["aurora-fast"]}}}
        m, d = router.choose("def f(): pass", lambda x: x == "aurora-fast", tab)
        self.assertEqual(m, "aurora-fast"); self.assertTrue(d["outside_route"])

    def test_bad_table_file_falls_back_to_default(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f: f.write("{not json")
        self.assertIs(router.load_table(f.name), router.DEFAULT)
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f: json.dump({"routes": []}, f)
        self.assertIs(router.load_table(f.name), router.DEFAULT)

    def test_candidates(self):
        self.assertEqual(router.candidates(self.TABLE), ["aurora-pro", "aurora-fast"])


class CommittedTable(unittest.TestCase):
    """The measured table shipped in data/route_table.json (general-v4): no category left the aurora-pro baseline."""
    def setUp(self):
        self.tab = router.load_table()
        self.assertIsNot(self.tab, router.DEFAULT); self.assertTrue(self.tab["version"].startswith("measured-"))

    def test_exact_lane_never_first(self):
        q = "Quanto é 17% de 2340 euros mais 45 euros?"
        self.assertEqual(router.classify(q)[0], "math")
        for allowed, want in [(ALL, "aurora-pro"), (lambda m: m == "aurora-pro", "aurora-pro"), (lambda m: m == "aurora-fast", "aurora-fast")]:
            m, d = router.choose(q, allowed, self.tab)
            self.assertEqual(m, want); self.assertFalse(m.startswith("exact:"))

    def test_every_route_starts_with_baseline(self):
        for cat, r in self.tab["routes"].items(): self.assertEqual(r["models"][0], "aurora-pro", cat)


if __name__ == "__main__":
    unittest.main()
