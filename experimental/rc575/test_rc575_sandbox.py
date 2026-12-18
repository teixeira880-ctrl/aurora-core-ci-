import json
import unittest
from pathlib import Path

from rc575_sandbox import OUTPUT_LIMIT, run_guest


class SandboxTests(unittest.TestCase):
    def test_guest_output(self):
        result = run_guest("print(sum(range(10)))")
        self.assertEqual((result["exit_code"], result["stdout"]), (0, "45\n"))

    def test_guest_state_is_fresh(self):
        first = run_guest("import builtins; builtins.aurora_marker = 42")
        second = run_guest("import builtins; print(hasattr(builtins, 'aurora_marker'))")
        self.assertEqual(first["exit_code"], 0)
        self.assertEqual((second["exit_code"], second["stdout"]), (0, "False\n"))

    def test_host_files_denied(self):
        path = str(Path(__file__).resolve())
        result = run_guest(f"open({path!r}, encoding='utf-8').read()")
        self.assertNotEqual(result["exit_code"], 0)
        self.assertNotIn("import unittest", result["stdout"])

    def test_environment_empty(self):
        result = run_guest("import os; print(dict(os.environ))")
        self.assertEqual(json.loads(result["stdout"]), {})

    def test_network_denied(self):
        result = run_guest("import socket; socket.socket()")
        self.assertNotEqual(result["exit_code"], 0)

    def test_instruction_limit(self):
        self.assertEqual(run_guest("while True: pass")["trap"], "OUT_OF_FUEL")

    def test_memory_limit(self):
        result = run_guest("bytearray(80 * 1024**2)")
        self.assertNotEqual(result["exit_code"], 0)

    def test_output_limit(self):
        result = run_guest("print('x' * 20000)")
        self.assertEqual(len(result["stdout"]), OUTPUT_LIMIT)


if __name__ == "__main__":
    unittest.main()
