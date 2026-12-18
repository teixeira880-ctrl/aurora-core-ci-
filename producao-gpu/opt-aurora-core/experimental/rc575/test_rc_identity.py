import secrets
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from rc_identity import IdentityStore
from rc59_research import Corpus
from rc_studio import WorkspaceStudioServer


class IdentityTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.path = self.root / "identities.sqlite"
        self.store = IdentityStore(self.path)

    def test_expiry_and_token_persisted_only_as_digest(self):
        token = secrets.token_urlsafe(32)
        with patch("rc_identity.time.time", return_value=1000):
            profile = self.store.add("operator", ["project"], token, ttl=20)
        self.assertNotIn(token.encode(), self.path.read_bytes())
        with patch("rc_identity.time.time", return_value=1019):
            self.assertEqual(IdentityStore(self.path).authenticate(token), profile)
        with patch("rc_identity.time.time", return_value=1020):
            self.assertIsNone(self.store.authenticate(token))

    def test_rotation_revocation_and_no_token_reuse(self):
        original, next_token = (secrets.token_urlsafe(32) for _ in range(2))
        profile = self.store.add("operator", ["science"], original)
        self.store.rotate("operator", next_token)
        self.assertIsNone(self.store.authenticate(original))
        self.assertEqual(self.store.authenticate(next_token), profile)
        with self.assertRaises(sqlite3.IntegrityError):
            self.store.rotate("operator", original)
        self.assertEqual(self.store.authenticate(next_token), profile)
        self.assertTrue(self.store.revoke("operator"))
        self.assertIsNone(self.store.authenticate(next_token))

    def test_unknown_scope_rejected_and_separate_workspace_locations(self):
        token = secrets.token_urlsafe(32)
        with self.assertRaises(ValueError):
            self.store.add("operator", ["administrator"], token)
        first = self.store.add("operator", ["memory"], token)
        second = self.store.add("second", ["memory"], secrets.token_urlsafe(32))
        corpus = Corpus({"fixture.txt": "sample"})
        with WorkspaceStudioServer(0, self.store, self.root / "workspaces", corpus) as server:
            first_path = server.workspace_file(first.id, "skills.sqlite")
            second_path = server.workspace_file(second.id, "skills.sqlite")
            self.assertNotEqual(first_path, second_path)
            self.assertEqual(first_path.parent.name, first.id)
            with self.assertRaises(ValueError):
                server.workspace_file("../other", "skills.sqlite")
