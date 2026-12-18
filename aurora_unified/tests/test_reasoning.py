"""Reasoning Engine checker: deterministic checks on synthetic formulations (no model)."""
import asyncio, os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from reasoning import formal, tools, units as U, engine

Q_SLAB = "Uma laje tem 5 m por 4 m e 20 cm de espessura. Considerando 5 % de desperdício, quantos m³ de betão devem ser encomendados?"
F_SLAB = """PEDIDO: volume [m³]
```calc
c = 5 # m
l = 4 # m
e = 0.20 # m
d = 5 # %
v = c*l*e*(1 + d/100) # m³
resposta = v # m³
```"""
Q_BEAM = "Uma viga simplesmente apoiada tem 6 m de vão e suporta uma carga uniformemente distribuída de 12 kN/m. Qual é o momento fletor máximo, em kN·m?"
F_BEAM = """```calc
L = 6 # m
q = 12 # kN/m
M = momento_viga(L, q) # kN·m
resposta = M # kN·m
```"""


class Units(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(U.parse("kN·m"), {"M": 1, "L": 2, "T": -2})
        self.assertEqual(U.parse("m2"), {"L": 2})
        self.assertEqual(U.parse("m/s²"), {"L": 1, "T": -2})
        self.assertEqual(U.parse("€/mês"), {"EUR": 1, "T": -1})
        self.assertEqual(U.parse("%"), {"PCT": 1})
        self.assertIsNone(U.parse("furlongs"))


class Checks(unittest.TestCase):
    def test_correct_passes(self):
        r = formal.check(Q_SLAB, F_SLAB)
        self.assertTrue(r["passed"], formal.failures(r)); self.assertEqual(str(r["value"]), "21/5")

    def test_percent_misuse(self):
        r = formal.check(Q_SLAB, F_SLAB.replace("(1 + d/100)", "(1 + d)"))
        self.assertTrue(r["checks"]["units"])

    def test_invented_given(self):
        r = formal.check(Q_SLAB, F_SLAB.replace("d = 5 # %", "d = 7 # %"))
        self.assertTrue(r["checks"]["grounded"])

    def test_invented_constant(self):
        r = formal.check(Q_SLAB, F_SLAB.replace("c*l*e*", "c*l*e*1.37*"))
        self.assertTrue(r["checks"]["constants"])

    def test_unused_given(self):
        r = formal.check(Q_SLAB, F_SLAB.replace("v = c*l*e*(1 + d/100)", "v = c*l*e"))
        self.assertTrue(r["checks"]["used"])
        r = formal.check(Q_SLAB, F_SLAB.replace("v = c*l*e*(1 + d/100)", "v = c*l*e").replace("d = 5 # %", "d = 5 # % irrelevante"))
        self.assertFalse(r["checks"]["used"])

    def test_wrong_asked_dimension(self):
        r = formal.check(Q_SLAB, F_SLAB.replace("v = c*l*e*(1 + d/100) # m³", "v = c*l*(1 + d/100) # m³"))
        self.assertTrue(r["checks"]["units"] or r["checks"]["asked"])
        self.assertTrue(r["checks"]["asked"])

    def test_decimal_comma_and_abstain(self):
        r = formal.check(Q_SLAB, F_SLAB.replace("0.20", "0,20"))
        self.assertTrue(r["passed"])
        r = formal.check("Quanto recebo de juros?", "PEDIDO: juros [€]\nSEM_DADOS: falta o capital")
        self.assertEqual(r["kind"], "abstain"); self.assertIn("capital", r["missing"])

    def test_no_block(self):
        self.assertEqual(formal.check(Q_SLAB, "A resposta é 4,2.")["kind"], "none")

    def test_eval_outside_grammar(self):
        r = formal.check(Q_SLAB, F_SLAB.replace("resposta = v", "resposta = __import__('os')"))
        self.assertFalse(r["passed"])


class Iteration2(unittest.TestCase):
    def test_negative_area_fails_sign(self):
        q = "Um jardim mede 12 m por 8 m. Qual é a área, em m²?"
        r = formal.check(q, "```calc\na = 12 # m\nb = 8 # m\nresposta = b*b - a*a # m²\n```")
        self.assertTrue(r["checks"]["sign"])

    def test_accent_insensitive_names_and_scale_unit(self):
        q = "Nota 14 (escala 0 a 20). Qual é a nota?"
        r = formal.check(q, "```calc\npé_direito = 14 # 0-20\nresposta = pe_direito # 0-20\n```")
        self.assertTrue(r["passed"], formal.failures(r))


class Tools(unittest.TestCase):
    def test_beam_tool(self):
        r = formal.check(Q_BEAM, F_BEAM, tools=tools)
        self.assertTrue(r["passed"], formal.failures(r)); self.assertEqual(r["value"], 54); self.assertEqual(r["tools"], ["momento_viga"])

    def test_tool_argument_dimension(self):
        r = formal.check(Q_BEAM, F_BEAM.replace("q = 12 # kN/m", "q = 12 # kN"), tools=tools)
        self.assertTrue(r["checks"]["units"])

    def test_tool_not_available_without_flag(self):
        self.assertFalse(formal.check(Q_BEAM, F_BEAM)["passed"])

    def test_prestacao_raiz(self):
        self.assertAlmostEqual(float(tools._prestacao(1000, 1, 12)), 88.8488, places=3)
        self.assertAlmostEqual(float(tools._raiz(2)), 2 ** 0.5, places=9)


class Driver(unittest.TestCase):
    def run_engine(self, replies, q=Q_SLAB):
        it = iter(replies)
        async def call(msgs, mt): return next(it), {"prompt_tokens": 1, "completion_tokens": 1}
        return asyncio.run(engine.solve(q, call))

    def test_answer(self):
        r = self.run_engine([F_SLAB]); self.assertEqual(r["decision"], "answer"); self.assertTrue(r["reply"].endswith("RESPOSTA: 4.2"))

    def test_repair_then_answer(self):
        r = self.run_engine([F_SLAB.replace("(1 + d/100)", "(1 + d)"), F_SLAB])
        self.assertEqual(r["calls"], 2); self.assertEqual(r["decision"], "answer")

    def test_abstention_is_challenged_once(self):
        r = self.run_engine(["PEDIDO: volume\nSEM_DADOS: falta tudo", F_SLAB])
        self.assertEqual(r["first_kind"], "abstain"); self.assertEqual(r["decision"], "answer")
        r = self.run_engine(["SEM_DADOS: falta o capital", "SEM_DADOS: falta o capital, indispensável"])
        self.assertEqual(r["decision"], "abstain_model"); self.assertEqual(r["calls"], 2)

    def test_grounded_abstention_after_failed_repair(self):
        bad = F_SLAB.replace("(1 + d/100)", "(1 + d)")
        r = self.run_engine([bad, bad]); self.assertEqual(r["decision"], "abstain_checks"); self.assertTrue(r["reply"].endswith("RESPOSTA: SEM_DADOS"))


if __name__ == "__main__":
    unittest.main()
