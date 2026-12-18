import unittest
from unittest.mock import patch

from rc575_contracts import Case, check, repair


class ContractTests(unittest.TestCase):
    def test_guest_distinguishes_tuple_from_list(self):
        case = Case("tuple output", [3], [(3,)])
        self.assertIsNone(check("def solve(xs): return [(x,) for x in xs]", "solve", case))
        self.assertIsNotNone(check("def solve(xs): return [[x] for x in xs]", "solve", case))

    def test_guest_detects_mutation(self):
        case = Case("leave original order", [2, 1], [1, 2], one_pass=False)
        self.assertIsNotNone(check("def solve(xs): xs.sort(); return xs", "solve", case))

    def test_early_exit_cannot_satisfy_contract(self):
        self.assertIsNotNone(check("raise SystemExit(0)", "solve", Case("empty input", [], [])))

    def test_guest_exception_text_stays_out_of_feedback(self):
        source = "def solve(xs): raise TypeError('arbitrary model content')"
        failure = check(source, "solve", Case("empty input", [], []))
        self.assertEqual(failure["issue"], "TypeError")

    def test_repair_is_bounded_and_excludes_expected_value(self):
        original = "def solve(xs): return []"
        case = Case("reproduce the behavior", [1], ["private-expectation"])
        with patch("rc575_contracts.generate", return_value=original) as request, patch(
            "rc575_contracts.check", return_value={"requirement": case.requirement, "issue": "wrong value"}
        ):
            candidate, attempts = repair("Implement solve", "solve", original, [case], ["a", "b"])
        self.assertIsNone(candidate)
        self.assertEqual(len(attempts), 3)
        self.assertEqual(request.call_count, 2)
        self.assertIn(original, request.call_args_list[0].args[0])
        self.assertNotIn(original, request.call_args_list[1].args[0])
        for call in request.call_args_list:
            self.assertNotIn("private-expectation", call.args[0])


if __name__ == "__main__":
    unittest.main()
