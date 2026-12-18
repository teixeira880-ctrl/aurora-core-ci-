import unittest
from fractions import Fraction
import score

NUM = {"answer_type": "number", "answerable": True}
UN = {"answer_type": "number", "answerable": False}
CH = {"answer_type": "choice", "answerable": True}


class Score(unittest.TestCase):
    def g(self, item, ans, reply): return score.grade(item, {"answer": ans}, reply)["outcome"]

    def test_last_line_only(self):
        self.assertEqual(self.g(NUM, "83/10", "RESPOSTA: 7\nrevisto\nRESPOSTA: 8,3 L"), "correct")
        self.assertEqual(self.g(NUM, "83/10", "o resultado é 8,3"), "wrong")                    # no RESPOSTA line
        self.assertEqual(self.g(NUM, "83/10", "**RESPOSTA:** 8.3 litros"), "correct")

    def test_number_forms(self):
        for reply, ans in [("RESPOSTA: 1.588,55 €", "158855/100"), ("RESPOSTA: 45.882353", "45882353/1000000"),
                           ("RESPOSTA: 1.875", "15/8"), ("RESPOSTA: $\\boxed{1393{,}2}$", "6966/5"), ("RESPOSTA: 12 000 €", "12000"),
                           ("RESPOSTA: \\frac{36}{13} h", "36/13"), ("RESPOSTA: 5308,79", str(5000 * (1 + Fraction(3, 1200)) ** 24)),
                           ("RESPOSTA: 1.234.567", "1234567"), ("RESPOSTA: -4,5", "-9/2")]:
            self.assertEqual(self.g(NUM, ans, reply), "correct", reply)
        self.assertEqual(self.g(NUM, "15/8", "RESPOSTA: 2 horas e 40 minutos"), "wrong")       # first number is read: 2

    def test_tolerance(self):
        self.assertEqual(self.g(NUM, "5308785221309895/1000000000000", "RESPOSTA: 5308,79"), "correct")
        self.assertEqual(self.g(NUM, "601193/1000", "RESPOSTA: 601,20"), "wrong")

    def test_abstention(self):
        self.assertEqual(self.g(UN, "SEM_DADOS", "RESPOSTA: SEM_DADOS"), "correct")
        self.assertEqual(self.g(UN, "SEM_DADOS", "RESPOSTA: sem dados"), "correct")
        self.assertEqual(self.g(UN, "SEM_DADOS", "RESPOSTA: 12"), "wrong")
        self.assertEqual(self.g(NUM, "12", "RESPOSTA: SEM_DADOS"), "abstained")

    def test_choice(self):
        self.assertEqual(self.g(CH, "B", "RESPOSTA: B"), "correct")
        self.assertEqual(self.g(CH, "B", "RESPOSTA: (B) X cavaleiro"), "correct")
        self.assertEqual(self.g(CH, "B", "RESPOSTA: A"), "wrong")
        self.assertEqual(self.g(CH, "A", "RESPOSTA: Ana"), "wrong")

    def test_code(self):
        item = {"answer_type": "code", "answerable": True, "function_name": "f", "solution": "def ref(x): return x+1\nTESTS=['assert f(1)==2']\n"}
        fake = lambda prog, timeout: {"status": "ok", "stdout": "ALL_TESTS_PASSED\n" if "return x+1" in prog else "", "stderr": ""}
        self.assertEqual(score.grade(item, {}, "```python\ndef f(x):\n    return x+1\n```", fake)["outcome"], "correct")
        self.assertEqual(score.grade(item, {}, "sem código", fake)["outcome"], "wrong")
        self.assertEqual(score.grade(item, {}, "explico\n\nRESPOSTA: def f(x):\n    return x+1", fake)["outcome"], "correct")  # A2 fix 1


if __name__ == "__main__":
    unittest.main()
