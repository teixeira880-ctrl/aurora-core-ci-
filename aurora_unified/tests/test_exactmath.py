"""Exact arithmetic programs: correctness and refusal of everything outside the grammar (no execution ever happens)."""
import sys, time, unittest
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import exactmath as X  # noqa: E402


class Correct(unittest.TestCase):
    def test_word_problem_program(self):
        v, env = X.evaluate("eggs = 16\neaten = 3\nbaked = 4\nsold = eggs - eaten - baked\nanswer = sold * 2")
        self.assertEqual(v, 18); self.assertEqual(env["sold"], 9)

    def test_exact_decimals_and_fractions(self):
        self.assertEqual(X.evaluate("0.1 + 0.2")[0], Fraction(3, 10))
        self.assertEqual(X.evaluate("answer = 1/3 * 3")[0], 1)
        self.assertEqual(X.to_text(Fraction(1, 3)), "0.333333"); self.assertEqual(X.to_text(Fraction(10, 2)), "5")

    def test_functions_and_operators(self):
        self.assertEqual(X.evaluate("round(2.5)")[0], 2)                       # banker's rounding, as Python's round
        self.assertEqual(X.evaluate("round(1.2345, 2)")[0], Fraction(123, 100))
        self.assertEqual(X.evaluate("max(3, 7, 5) - min(2, 4) + abs(-1) + floor(2.7) + ceil(2.1)")[0], 7 - 2 + 1 + 2 + 3)
        self.assertEqual(X.evaluate("17 // 5 + 17 % 5 + 2 ** 10")[0], 3 + 2 + 1024)
        self.assertEqual(X.evaluate("-(3 - 5)")[0], 2)

    def test_last_expression_when_no_answer(self):
        self.assertEqual(X.evaluate("a = 2\na * 21")[0], 42)


class Refused(unittest.TestCase):
    BAD = ["__import__('os').system('id')", "open('/etc/passwd').read()", "x = (1).__class__", "import os", "def f(): pass",
           "lambda: 1", "[1, 2]", "'text'", "True + 1", "a.b = 1", "for i in range(3): pass", "x = y + 1", "print(1)",
           "round(x=1)", "a, b = 1, 2", "answer += 1", "1 if 2 else 3", "abs = 3", "", "x = 1e400", "f'{1}'"]

    def test_outside_grammar(self):
        for src in self.BAD:
            with self.assertRaises(X.ExactError, msg=src): X.evaluate(src)

    def test_cost_bounds_checked_before_work(self):
        t = time.monotonic()
        for src in ["9 ** 9 ** 9", "2 ** 100000", "(10 ** 60) ** 60", "x = 2 ** 64\ny = x ** 64", "1 / 0", "5 // 0", "0 ** -1",
                    "2 ** 0.5", "+".join(["1"] * 900), "a = 1\n" * 61, "x" * 5000]:
            with self.assertRaises(X.ExactError, msg=src[:40]): X.evaluate(src)
        self.assertLess(time.monotonic() - t, 2)

    def test_deep_nesting(self):
        for src in ["-" * 3990 + "1", "abs(" * 500 + "1" + ")" * 500]:
            with self.assertRaises(X.ExactError): X.evaluate(src)
        self.assertEqual(X.evaluate("(" * 150 + "1" + ")" * 150)[0], 1)

    def test_growth_by_repeated_squaring_is_bounded(self):
        src = "a = 10 ** 60\n" + "\n".join("a = a * a" for _ in range(20))
        with self.assertRaises(X.ExactError): X.evaluate(src)


if __name__ == "__main__":
    unittest.main()
