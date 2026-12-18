import unittest

from rc575_contracts import Case, check, repair
from rc575_symbolic import (
    InputRepresentation,
    normalize_indexed_input,
    promote_global_uniqueness,
)


class SymbolicRepairTests(unittest.TestCase):
    def test_numeric_endpoint_summary_with_empty_iterator(self):
        initial = "def endpoints(numbers):\n    if not numbers: return []\n    return [numbers[0], numbers[-1]]"
        candidate, attempts = repair(
            "Return the endpoints of a finite iterable", "endpoints", initial,
            [Case("empty sequence", [], [])], (),
            representation=InputRepresentation.FINITE_SEQUENCE,
        )
        self.assertEqual(attempts[-1]["rule"], "finite_sequence")
        self.assertIsNone(check(candidate, "endpoints", Case("endpoints", [0, -4, 17], [0, 17])))

    def test_transform_leaves_unmatched_algorithm_alone(self):
        source = "def add(numbers): return sum(numbers)"
        self.assertIsNone(normalize_indexed_input(source, "add", InputRepresentation.FINITE_SEQUENCE))
        self.assertIsNone(promote_global_uniqueness(source, "add"))

    def test_unique_filter_avoids_name_collision(self):
        source = """
def labels(values, *, _aurora_seen=None):
    seen = []
    for value in values:
        if not seen or seen[-1] != value:
            seen.append(value)
    return seen
"""
        fixed = promote_global_uniqueness(source, "labels")
        self.assertIn("_aurora_seen_ = set()", fixed)
        self.assertIsNone(check(fixed, "labels", Case("nonadjacent duplicates", ["q", "r", "q"], ["q", "r"])))

    def test_no_implicit_semantic_rewrite(self):
        source = """
def consecutive(values):
    out = []
    for value in values:
        if not out or out[-1] != value:
            out.append(value)
    return out
"""
        case = Case("remove adjacent duplicates", [2, 2, 3, 2], [2, 3, 2])
        fixed, attempts = repair("Remove adjacent duplicates", "consecutive", source, [case], ())
        self.assertEqual(fixed, source)
        self.assertEqual(len(attempts), 1)
