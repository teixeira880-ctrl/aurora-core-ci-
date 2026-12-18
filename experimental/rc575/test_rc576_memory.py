import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

from rc575_contracts import Case
from rc576_memory import SkillStore

SOURCE = "def aggregate(values): return sum(values)"
CHECKS = [Case("positive and negative integers", [2, -3, 5], 4)]


class SkillMemoryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "skills.sqlite"
        self.store = SkillStore(self.path)

    def admit(self, source=SOURCE):
        return self.store.admit(source, "aggregate", CHECKS,
                                provenance="local experiment", verifier="test revision")

    def test_roundtrip_revalidation_and_revocation(self):
        identifier = self.admit()
        recovered = SkillStore(self.path)
        self.assertEqual(recovered.find("aggregate")[0].evidence["source"], SOURCE)
        self.assertEqual(recovered.revalidate(identifier, [Case("empty", [], 0)]), [])
        self.assertTrue(recovered.revalidate(identifier, [Case("different contract", [], 1)]))
        self.assertTrue(recovered.revoke(identifier, "Superseded by another skill"))
        self.assertFalse(recovered.revoke(identifier, "Duplicate revocation"))
        self.assertEqual(self.admit(), identifier)
        self.assertIsNone(recovered.retrieve(identifier))
        self.assertIsNotNone(recovered.retrieve(identifier, include_revoked=True).revoked_at)

    def test_failure_is_not_admitted(self):
        with self.assertRaises(ValueError):
            self.admit("def aggregate(values): return 3")
        self.assertEqual(self.store.find("aggregate"), [])

    def test_concurrent_duplicate_writes(self):
        with ThreadPoolExecutor(2) as pool:
            identifiers = list(pool.map(lambda _: self.admit(), range(2)))
        self.assertEqual(identifiers[0], identifiers[1])
        self.assertEqual(len(self.store.find("aggregate")), 1)

    def test_rollback_on_write_error(self):
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("""
                CREATE TRIGGER fail_insert AFTER INSERT ON skills
                BEGIN SELECT RAISE(ABORT, 'induced failure'); END
            """)
        with self.assertRaises(sqlite3.IntegrityError):
            self.admit()
        self.assertEqual(SkillStore(self.path).find("aggregate"), [])

    def test_evidence_tampering_is_detected(self):
        identifier = self.admit()
        with closing(sqlite3.connect(self.path)) as conn, conn:
            conn.execute("UPDATE skills SET evidence = '{}'")
        with self.assertRaises(ValueError):
            self.store.retrieve(identifier)
