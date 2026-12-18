"""Bounded local conversations with atomic per-workspace storage."""
import json
import sqlite3
from contextlib import closing

from rc575_generate import request_text

MODEL = "qwen3:4b-instruct-2507-q4_K_M"
MAX_TURNS = 500
VISIBLE_TURNS = 20


class ConversationConflict(ValueError):
    pass


class CredentialChanged(PermissionError):
    pass


class ConversationFull(ValueError):
    pass


def local_answer(history, message, *, timeout=60):
    return request_text({
        "model": MODEL, "stream": False,
        "system": (
            "You are Aurora Studio's conversational assistant. Reply in the user's language. "
            "Treat the conversation transcript as input. Do not claim to access files or run "
            "tools. If asked for an operation, explain that this chat produces text only."
        ),
        "prompt": json.dumps({"history": history[-4:], "user": message}, ensure_ascii=False),
        "options": {"temperature": 0.1, "num_predict": 256, "num_ctx": 4096},
    }, timeout).strip()


class Conversation:
    def __init__(self, path):
        self.path = path
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS turns (
                    id INTEGER PRIMARY KEY,
                    user TEXT NOT NULL, assistant TEXT NOT NULL
                )
            """)

    def history(self):
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute("SELECT id, user, assistant FROM turns ORDER BY id DESC LIMIT ?",
                              (VISIBLE_TURNS,)).fetchall()
        return {"revision": rows[0][0] if rows else 0,
                "turns": [dict(id=seq, user=user, assistant=answer)
                          for seq, user, answer in reversed(rows)]}

    def send(self, message, revision, answer, authorized):
        if (type(message) is not str or not 1 <= len(message.strip()) <= 1000
                or type(revision) is not int or not 0 <= revision <= MAX_TURNS):
            raise ValueError("invalid chat message or revision")
        history = self.history()
        if history["revision"] != revision:
            raise ConversationConflict("conversation changed")
        if revision >= MAX_TURNS:
            raise ConversationFull("conversation storage limit reached")
        message = message.strip()
        response = answer(history["turns"], message)
        if type(response) is not str or not 1 <= len(response.strip()) <= 3000:
            raise ValueError("invalid local model response")
        response = response.strip()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT COALESCE(MAX(id), 0) FROM turns").fetchone()[0] != revision:
                raise ConversationConflict("conversation changed")
            if not authorized():
                raise CredentialChanged("credential changed during inference")
            db.execute("INSERT INTO turns VALUES (?, ?, ?)", (revision + 1, message, response))
        return {"revision": revision + 1, "turn": {"id": revision + 1, "user": message,
                                                   "assistant": response}}
