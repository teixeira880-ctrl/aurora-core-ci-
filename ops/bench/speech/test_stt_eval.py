import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stt_eval as E


class Scoring(unittest.TestCase):
    def test_normalise_keeps_accents_drops_punctuation(self):
        self.assertEqual(E.normalise("Olá, Mundo!  É  ação."), "olá mundo é ação")

    def test_edits(self):
        self.assertEqual(E._edits("a b c".split(), "a b c".split()), 0)
        self.assertEqual(E._edits("a b c".split(), "a x c".split()), 1)          # substitution
        self.assertEqual(E._edits("a b c".split(), "a c".split()), 1)            # deletion
        self.assertEqual(E._edits("a b".split(), "a b c d".split()), 2)          # insertions
        self.assertEqual(E._edits([], "a".split()), 1)

    def test_score_and_bootstrap(self):
        rows = E.score([("o gato", "o gato"), ("um cão grande", "um cão")])
        self.assertEqual(rows[0][:2], (0, 2)); self.assertEqual(rows[1][:2], (1, 3))
        lo, hi = E.boot(rows, 0, n=200)
        self.assertTrue(0 <= lo <= 0.2 <= hi <= 1)

    def test_bootstrap_by_group_is_wider_for_correlated_rows(self):
        rows = [(0, 10, 0, 10)] * 5 + [(10, 10, 10, 10)] * 5          # two sentences, five recordings each
        lo_g, hi_g = E.boot(rows, 0, n=500, groups=["a"] * 5 + ["b"] * 5)
        lo_u, hi_u = E.boot(rows, 0, n=500)
        self.assertGreater(hi_g - lo_g, hi_u - lo_u)

    @unittest.skipUnless(os.environ.get("STT_DATA"), "STT_DATA not set")
    def test_pinned_data(self):
        its = E.items(os.environ["STT_DATA"])
        self.assertEqual(len(its), 386)
        self.assertTrue(all(os.path.exists(os.path.join(os.environ["STT_DATA"], "dev", i["wav"])) for i in its))
        a = E.read_wav(os.path.join(os.environ["STT_DATA"], "dev", its[0]["wav"]))
        self.assertAlmostEqual(len(a) / 16000, its[0]["seconds"], places=2)


if __name__ == "__main__":
    unittest.main()
