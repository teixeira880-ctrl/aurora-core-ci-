import hashlib
import unittest

from rc_table import analyze

DATA = b'category,notes,value\r\nA,"first, item",0.125\r\nB,"line 1\r\nline 2",-4\r\nA,third,0.250\r\n'


class TableTests(unittest.TestCase):
    def test_exact_filtered_mean_and_row_provenance(self):
        result = analyze(DATA, "mean", "value", filter_column="category", equals="A")
        self.assertEqual(result["value"], "3/16")
        self.assertEqual(result["matched_rows"], [[2, 2], [5, 5]])
        self.assertEqual(result["source_sha256"], hashlib.sha256(DATA).hexdigest())

    def test_multiline_provenance_and_negative_extremum(self):
        result = analyze(DATA, "minimum", "value")
        self.assertEqual(result["value"], "-4")
        self.assertEqual(result["matched_rows"], [[2, 2], [3, 4], [5, 5]])

    def test_empty_selection_abstains_for_mean(self):
        result = analyze(DATA, "mean", "value", filter_column="category", equals="C")
        self.assertEqual(result["status"], "abstained")
        self.assertEqual(result["matched_rows"], [])

    def test_rejects_bad_schema_and_invalid_numbers(self):
        for raw in (b"value,value\n0,1", b"value\n0,1", b"value\n=SUM(A1)", b'value\n"1'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                analyze(raw, "sum", "value")

    def test_utf8_bom_and_count(self):
        result = analyze(b"\xef\xbb\xbfsku\nAA\nBB", "count", filter_column="sku", equals="BB")
        self.assertEqual((result["value"], result["matched_rows"]), ("1", [[3, 3]]))
