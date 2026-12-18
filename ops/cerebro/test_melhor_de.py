import unittest, melhor_de as M


class T(unittest.TestCase):
    def setUp(self):
        self.r = {"a": ("A resposta é 0,90 m.", ""), "b": ("<think>pensei muito</think>\n\nA largura mínima é 0,77 m (DL 163/2006).", ""), "c": ("", "")}
        M.chat = lambda model, msgs, n, temp=0.3, fmt=None: ('{"melhor": 2, "nota": 5}', "") if model == M.JUIZ else self.r[model]
    def test_kb_regra(self):
        r = M.tratar({"messages": [{"role": "user", "content": "largura?"}], "kb_valores": ["0,77"]}, ["a", "b", "c"])
        self.assertEqual(r["vencedor"], "b"); self.assertTrue(r["pensa"]); self.assertIn("<think>\npensei muito\n</think>", r["messages"][-1]["content"])
    def test_juiz_e_nota(self):
        r = M.tratar({"messages": [{"role": "user", "content": "q"}]}, ["a", "b"]); self.assertEqual(r["vencedor"], "b")
        M.chat = lambda model, msgs, n, temp=0.3, fmt=None: ('{"melhor": 1, "nota": 3}', "") if model == M.JUIZ else self.r[model]
        self.assertIsNone(M.tratar({"messages": [{"role": "user", "content": "q"}]}, ["a", "b"]))   # nota < 4: nada guardado
    def test_sem_candidatas(self):
        self.assertIsNone(M.tratar({"messages": [{"role": "user", "content": "q"}], "kb_valores": ["9,99"]}, ["a", "b"]))


if __name__ == "__main__": unittest.main()
