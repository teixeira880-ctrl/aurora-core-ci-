"""Tests of the general-benchmark protocol, statistics and graders. The grader validation needs the fetched data
(set BENCH_DATA, see fetch.py) and the sandbox; without them those tests are skipped, never faked."""
import json, os, sys, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import protocol as P
import report as R
import sandbox

DATA = os.environ.get("BENCH_DATA")


class Extraction(unittest.TestCase):
    def test_choice(self):
        for t, want in [("B", "B"), ("B.", "B"), ("(C)", "C"), ("Answer: D", "D"), ("The answer is A.", "A"), ("answer is (b)", "B"),
                        ("<think>maybe A</think>C", "C"), ("", None), ("I am not sure", None), ("E", None)]:
            self.assertEqual(P.extract_choice(t, 4), want, t)

    def test_number(self):
        for t, want in [("so 3+4=7\nAnswer: 7", 7), ("Answer: $1,250.", 1250), ("Answer: -3.5", -3.5), ("Answer: 2\nAnswer: 18", 18),
                        ("The result is 42", None), ("**Answer:** 12", 12), ("Answer: **12**", 12)]:
            self.assertEqual(P.extract_number(t), want, t)

    def test_code(self):
        self.assertEqual(P.extract_code("x\n```python\ndef f():\n    return 1\n```\ny"), "def f():\n    return 1\n")
        self.assertEqual(P.extract_code("```\nprint(1)\n```"), "print(1)\n")
        self.assertEqual(P.extract_code("```python\ndef f(): pass"), "def f(): pass")
        self.assertEqual(P.extract_code("def f(): pass"), "def f(): pass\n")                  # v3: unfenced code
        self.assertEqual(P.extract_code("<think>\n\n</think>\n\nimport re\ndef f(): pass"), "import re\ndef f(): pass\n")
        self.assertIsNone(P.extract_code("Here is the function: def f(): pass"))            # prose first: not code
        self.assertIsNone(P.extract_code("A função soma dois números."))

    def test_prompts_frozen(self):
        it = {"question": "Q?", "choices": ["a", "b"]}
        self.assertTrue(P.prompt("mmlu", it).endswith("Question: Q?\nA. a\nB. b\n\nAnswer:"))
        self.assertEqual(P.PROTOCOL, "general-v4")      # bump deliberately; see BENCH_PROTOCOL_CHANGES.md


class ExactSuite(unittest.TestCase):
    IT = {"question": "q", "answer": "18"}

    def test_unfenced_program_v4(self):
        self.assertTrue(P.grade("gsm8k_exact", self.IT, "eggs = 16 - 3 - 4\nanswer = eggs * 2")["correct"])
        self.assertTrue(P.grade("gsm8k_exact", self.IT, "<think>\n</think>\neggs = 16 - 3 - 4\nanswer = eggs * 2\n")["correct"])
        g = P.grade("gsm8k_exact", self.IT, "The answer is 18.\nanswer = 18")          # prose + code: not a whole program
        self.assertFalse(g["parsed"])

    def test_grade_program(self):
        g = P.grade("gsm8k_exact", self.IT, "```python\neggs = 16 - 3 - 4\nanswer = eggs * 2\n```")
        self.assertEqual((g["correct"], g["parsed"], g["extracted"]), (True, True, "18"))
        g = P.grade("gsm8k_exact", self.IT, "```python\nanswer = 17\n```"); self.assertEqual((g["correct"], g["parsed"]), (False, True))

    def test_refused_program_is_unparseable(self):
        g = P.grade("gsm8k_exact", self.IT, "```python\nimport os\nanswer = 18\n```")
        self.assertEqual((g["correct"], g["parsed"]), (False, False)); self.assertIn("exact_error", g["detail"])
        self.assertTrue(P.grade("gsm8k_exact", self.IT, "answer = 18")["parsed"])    # v4: a whole unfenced program parses

    def test_same_items_as_gsm8k(self):
        self.assertEqual(P.DATA_OF["gsm8k_exact"], "gsm8k"); self.assertIn("answer", P.prompt("gsm8k_exact", {"question": "q"}))


class Stats(unittest.TestCase):
    def test_wilson(self):
        lo, hi = R.wilson(10, 20); self.assertAlmostEqual(lo, 0.2993, 3); self.assertAlmostEqual(hi, 0.7007, 3)
        self.assertEqual(R.wilson(0, 0), (0.0, 0.0)); self.assertEqual(R.wilson(20, 20)[1], 1.0)

    def test_mcnemar(self):
        self.assertEqual(R.mcnemar_exact(0, 0), 1.0)
        self.assertAlmostEqual(R.mcnemar_exact(0, 6), 0.03125, 6)      # 2 * 0.5^6
        self.assertAlmostEqual(R.mcnemar_exact(3, 3), 1.0, 6)

    def test_paired_only_on_common_items(self):
        rows = [{"arm": a, "suite": "mbpp", "id": i, "correct": c, "parsed": True, "error": None, "seconds": 1, "usage": {}}
                for a, i, c in [("x", "1", True), ("x", "2", False), ("y", "1", False), ("y", "2", False), ("y", "3", True)]]
        p = R.summarise(rows)["paired"][0]
        self.assertEqual((p["n"], p["only_a"], p["only_b"]), (2, 1, 0))


class RouteRule(unittest.TestCase):
    """The pre-registered decision rule on synthetic outcomes (no measured data involved)."""
    def rows(self, arm, suite, pattern):
        return [{"arm": arm, "suite": suite, "id": str(i), "correct": c} for i, c in enumerate(pattern)]

    def test_significant_winner_takes_the_route_and_ties_keep_baseline(self):
        import build_route_table as B
        rows = (self.rows("direct-pro", "gsm8k", [True] * 5 + [False] * 15) + self.rows("direct-fast", "gsm8k", [True] * 4 + [False] * 16)
                + self.rows("direct-fast", "gsm8k_exact", [True] * 15 + [False] * 5)
                + self.rows("direct-pro", "mmlu", [True, False] * 10) + self.rows("direct-fast", "mmlu", [False, True] * 10))
        t = B.decide(B.outcomes(rows))
        self.assertEqual(t["routes"]["math"]["models"][0], "exact:aurora-fast"); self.assertIn("McNemar", t["routes"]["math"]["basis"])
        self.assertEqual(t["routes"]["knowledge"]["models"][0], "aurora-pro")       # 10 vs 10 discordant: no change
        self.assertIn("baseline kept", t["routes"]["knowledge"]["basis"])

    def test_small_better_is_not_enough(self):
        import build_route_table as B
        rows = self.rows("direct-pro", "mbpp", [True] * 10 + [False] * 10) + self.rows("direct-fast", "mbpp", [True] * 13 + [False] * 7)
        self.assertEqual(B.decide(B.outcomes(rows))["routes"]["code"]["models"][0], "aurora-pro")   # 3 vs 0 discordant, p=0.25


@unittest.skipUnless(DATA and sandbox.available(), "needs BENCH_DATA and the grader sandbox")
class GraderValidation(unittest.TestCase):
    """The reference solutions must pass and a wrong solution must fail: otherwise model scores would measure the grader."""

    def _items(self, suite):
        with open(Path(DATA) / (suite + ".jsonl"), encoding="utf-8") as f: return [json.loads(l) for l in f]

    def test_humaneval_canonical_all_pass(self):
        bad = []
        for it in self._items("humaneval"):
            g = P.grade("humaneval", it, "```python\n" + it["prompt"] + it["canonical"] + "```", sandbox.run)
            if not g["correct"]: bad.append((it["id"], g["detail"]["stderr_tail"][-120:]))
        self.assertEqual(bad, [])

    def test_humaneval_whole_function_branch(self):
        """Model returns only the target function (signature + body), without the prompt's helpers: must still pass."""
        import re
        bad = []
        for it in self._items("humaneval"):
            m = re.search(r"^def\s+%s\s*\(" % re.escape(it["entry_point"]), it["prompt"], re.M)
            g = P.grade("humaneval", it, "```python\n" + it["prompt"][m.start():] + it["canonical"] + "```", sandbox.run)
            if not g["correct"]: bad.append(it["id"])
        self.assertEqual(bad, [])

    def test_mbpp_canonical_all_pass(self):
        bad = []
        for it in self._items("mbpp"):
            g = P.grade("mbpp", it, "```python\n" + it["canonical"] + "\n```", sandbox.run)
            if not g["correct"]: bad.append((it["id"], g["detail"]["stderr_tail"][-120:]))
        self.assertEqual(bad, [])

    def test_wrong_solutions_fail(self):
        he = self._items("humaneval")[0]; mb = self._items("mbpp")[0]
        self.assertFalse(P.grade("humaneval", he, "```python\ndef %s(*a, **k):\n    return None\n```" % he["entry_point"], sandbox.run)["correct"])
        self.assertFalse(P.grade("mbpp", mb, "```python\ndef nothing():\n    pass\n```", sandbox.run)["correct"])

    def test_gold_answers_grade_correct(self):
        for suite in ("mmlu", "arc_challenge"):
            for it in self._items(suite)[:200]: self.assertTrue(P.grade(suite, it, it["answer"])["correct"])
        for it in self._items("gsm8k")[:200]: self.assertTrue(P.grade("gsm8k", it, "Answer: " + it["answer"])["correct"], it["answer"])


if __name__ == "__main__":
    unittest.main()
