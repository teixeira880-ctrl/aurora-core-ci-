import ast
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import rc575_generate as draft


class Response:
    def __init__(self, source="def answer(): return 42", reason="stop"):
        self.payload = json.dumps({
            "done_reason": reason, "response": json.dumps({"source": source})
        }).encode()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, limit):
        return self.payload[:limit]


class GeneratorTests(unittest.TestCase):
    def test_request_and_syntax(self):
        with patch.object(draft.urllib.request, "build_opener") as build:
            build.return_value.open.return_value = Response()
            result = draft.generate("Write answer")
        request = build.return_value.open.call_args.args[0]
        self.assertEqual(request.full_url, draft.ENDPOINT)
        self.assertEqual(json.loads(request.data)["prompt"], "Write answer")
        self.assertEqual(ast.parse(result).body[0].name, "answer")

    def test_incomplete(self):
        with patch.object(draft.urllib.request, "build_opener") as build:
            build.return_value.open.return_value = Response(reason="length")
            with self.assertRaises(ValueError):
                draft.generate("Write answer")

    def test_bad_syntax(self):
        with patch.object(draft.urllib.request, "build_opener") as build:
            build.return_value.open.return_value = Response("def ???")
            with self.assertRaises(SyntaxError):
                draft.generate("Write answer")

    def test_invalid_task(self):
        for task in ("   ", "a" * 4001):
            with self.subTest(length=len(task)), self.assertRaises(ValueError):
                draft.generate(task)

    def test_existing_file_survives(self):
        with tempfile.TemporaryDirectory() as root:
            target = Path(root) / "existing.py"
            target.write_text("# existing", encoding="utf-8")
            with patch.object(draft, "generate", return_value="pass"), patch(
                "sys.argv", ["generate", "task", str(target)]
            ), patch("sys.stderr"):
                self.assertEqual(draft.main(), 1)
            self.assertEqual(target.read_text(encoding="utf-8"), "# existing")
