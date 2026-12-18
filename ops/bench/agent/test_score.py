import unittest, score


class Score(unittest.TestCase):
    def test_forms(self):
        for t, v in [("Total: 1.588,55 €", 1588.55), ("1588,545", 1588.545), ("são 1588.545 euros", 1588.545), ("9,58 L", 9.58),
                     ("479/50", 9.58), ("passo 1: 3; resultado 12", 12.0), ("-4,5", -4.5), (r"$$ \boxed{\frac{36}{13}} \text{ horas} $$", 36 / 13), (r"\dfrac{7}{2}", 3.5), (2.77, 2.77), ("45.882353", 45.882353), (r"\boxed{1.875}", 1.875), ("1.234.567", 1234567.0), ("1.588,55", 1588.55)]:
            self.assertAlmostEqual(score.last_number(t), v, msg=t)
        self.assertIsNone(score.last_number("sem número"))

    def test_tolerance(self):
        self.assertTrue(score.correct("875,03 €", 875.031225))
        self.assertFalse(score.correct("875,10 €", 875.031225))
        self.assertTrue(score.correct("2,4 horas", 2.4)); self.assertTrue(score.correct("3,08 h", 40 / 13)); self.assertFalse(score.correct("3,1 h", 40 / 13))
        self.assertFalse(score.correct("nenhum", 2.4))


if __name__ == "__main__":
    unittest.main()
