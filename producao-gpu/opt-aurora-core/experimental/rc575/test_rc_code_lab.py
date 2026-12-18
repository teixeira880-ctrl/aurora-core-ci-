import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from rc_code_lab import CodeLab
from rc_conversation import CredentialChanged

CASES = [{"label": "confidential-case-label", "input": [1173, 2029], "expected": 3202}]


class CodeLabTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "code.sqlite"
        self.lab = CodeLab(self.path)

    def test_repair_keeps_original_and_never_prompts_with_test_values(self):
        bad = "def total(values): return 0"
        good = "def total(values): return sum(values)"
        with patch("rc_code_lab.generate", side_effect=[bad, good]) as model:
            original = self.lab.create("Sum the integers.", "total", CASES, lambda: True)
            repaired = self.lab.repair(original["id"], lambda: True)
        self.assertEqual(original["evidence"]["passed"], 0)
        self.assertEqual(repaired["evidence"]["passed"], 1)
        self.assertEqual(repaired["parent"], original["id"])
        self.assertEqual(self.lab.retrieve(original["id"])["source"], bad)
        for call in model.call_args_list:
            prompt = call.args[0]
            for secret in ("1173", "2029", "3202", "confidential-case-label"):
                self.assertNotIn(secret, prompt)

    def test_rejects_unsupported_case_before_generation(self):
        with patch("rc_code_lab.generate") as model:
            with self.assertRaises(ValueError):
                self.lab.create("Sum the integers.", "total",
                                [{"label": "bad", "input": [], "expected": {"sum": 0}}],
                                lambda: True)
        model.assert_not_called()

    def test_revocation_during_generation_does_not_store_draft(self):
        with patch("rc_code_lab.generate", return_value="def total(values): return sum(values)"):
            with self.assertRaises(CredentialChanged):
                self.lab.create("Sum the integers.", "total", CASES, lambda: False)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM drafts").fetchone()[0], 0)

    def test_syntax_error_is_reported_as_model_failure(self):
        with patch("rc_code_lab.generate", return_value="def ?"):
            with self.assertRaisesRegex(OSError, "valid Python"):
                self.lab.create("Sum the integers.", "total", CASES, lambda: True)
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM drafts").fetchone()[0], 0)
