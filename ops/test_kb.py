"""Base de legislação (kb): divisão em artigos, pesquisa BM25 e citação. Usa uma fixture curta, não os textos completos."""
import os, sys, tempfile, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "aurora_unified")]
import kb

FIX = os.path.join(HERE, "fixtures_kb")


class KB(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.counts = kb.build(FIX, os.path.join(cls.tmp, "index.json"))
        cls.idx = kb.load(os.path.join(cls.tmp, "index.json"))

    def test_parse(self):
        self.assertEqual(self.counts, {"ACESSIBILIDADES": 3, "RGEU": 6})
        a65 = next(a for a in self.idx["artigos"] if a["artigo"] == "65")
        self.assertNotIn("Alterado pelo", a65["texto"]); self.assertNotIn("Ver alterações", a65["texto"])
        self.assertTrue(a65["fonte"].startswith("https://diariodarepublica.pt/"))
        self.assertIn("Disposições interiores", a65["secao"])
        self.assertTrue(next(a for a in self.idx["artigos"] if a["artigo"] == "70")["revogado"])

    def test_search(self):
        for q, art in [("qual o pé-direito mínimo numa habitação?", "65"), ("área mínima da casa de banho num T3", "68"),
                       ("dimensão mínima de um quarto pequeno", "69"), ("área das janelas de um quarto", "71"), ("RGEU artigo 69", "69")]:
            with self.subTest(q=q):
                self.assertEqual(kb.search(self.idx, q)[0]["artigo"], art)

    def test_anexo(self):
        r = kb.search(self.idx, "largura mínima de uma porta acessível")
        self.assertEqual(kb.citar(r[0]), "ACESSIBILIDADES, anexo, secção 4.9")
        self.assertIn("0,77 m", kb.frase(r[0], "largura mínima de uma porta acessível"))
        self.assertIn("Capítulo 4", r[0]["secao"])
        self.assertEqual(kb.search(self.idx, "secção 2.4 acessibilidades")[0]["artigo"], "anexo-2.4")

    def test_nothing(self):
        fracos = kb.search(self.idx, "taxa de juro do crédito habitação")
        self.assertTrue(all(a["score"] < 3.0 for a in fracos), fracos)   # fixture curta: pontuações baixas por natureza
        self.assertEqual(kb.search(self.idx, "pé-direito", diploma="REH"), [])

    def test_frase_literal(self):
        a = kb.search(self.idx, "pé-direito mínimo em corredores")[0]
        f = kb.frase(a, "pé-direito mínimo em corredores")
        self.assertIn("2,20 m", f)
        for parte in f.split(" … "):
            self.assertIn(parte, a["texto"].replace("\n", " "))   # nunca reescreve o texto da lei
        self.assertEqual(kb.citar(a), "RGEU, art. 65.º")

    def test_janela(self):
        a = {"texto": "\n".join(["a) linha sem nada %d" % i for i in range(40)] + ["b) exterior do edifício e quartos:", "i) 33 dB em zonas mistas"] + ["c) outra %d" % i for i in range(40)])}
        j = kb.janela(a, "fachada de um quarto em zona mista", 300)
        self.assertIn("33 dB", j); self.assertIn("b) exterior", j); self.assertLessEqual(len(j), 310)
        self.assertEqual(kb.janela({"texto": "curto"}, "x"), "curto")

    def test_diploma_of(self):
        self.assertEqual(kb.diploma_of("o que diz o RT-SCIE sobre saídas"), "RT-SCIE")
        self.assertEqual(kb.diploma_of("segurança contra incêndio"), "SCIE")
        self.assertEqual(kb.diploma_of("taxa de IVA em obras"), "CIVA")
        self.assertIsNone(kb.diploma_of("pé-direito"))


if __name__ == "__main__":
    unittest.main()


class TestDegenerada(unittest.TestCase):
    def test_ciclo_e_respostas_normais(self):
        import importlib, sys
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "aurora_unified"))
        from orchestrator import degenerada
        self.assertTrue(degenerada("эгдээлээс\n" + "гдээлээс\n" * 15))      # visto no telemóvel: «fala em urdu»
        self.assertTrue(degenerada("гдээлээс " * 20))
        self.assertFalse(degenerada("Volume total de betão: 2,304 m³"))
        self.assertFalse(degenerada("### Dados\n---\n- a\n---\n- b\n---\n---\n---\n---\n---\n---"))
