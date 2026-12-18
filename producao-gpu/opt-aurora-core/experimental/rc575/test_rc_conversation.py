import tempfile
import unittest
from pathlib import Path

from rc_conversation import Conversation, ConversationConflict, CredentialChanged


class ConversationTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)

    def test_isolated_history_survives_reopen(self):
        first = Conversation(self.root / "alice.sqlite")
        second = Conversation(self.root / "bob.sqlite")
        first.send("local message", 0, lambda prior, _: "confirmed" if not prior else "", lambda: True)
        history = Conversation(self.root / "alice.sqlite").history()
        self.assertEqual(history["turns"][0]["assistant"], "confirmed")
        self.assertEqual(history["revision"], 1)
        self.assertEqual(second.history(), {"revision": 0, "turns": []})

    def test_changed_credential_cannot_commit_turn(self):
        first = Conversation(self.root / "alice.sqlite")
        with self.assertRaises(CredentialChanged):
            first.send("local message", 0, lambda *_: "response", lambda: False)
        self.assertEqual(first.history()["revision"], 0)

    def test_stale_revision_does_not_invoke_inference(self):
        first = Conversation(self.root / "alice.sqlite")
        first.send("initial", 0, lambda *_: "response", lambda: True)
        with self.assertRaises(ConversationConflict):
            first.send("second", 0, lambda *_: self.fail("unexpected inference"), lambda: True)
        self.assertEqual(first.history()["revision"], 1)
