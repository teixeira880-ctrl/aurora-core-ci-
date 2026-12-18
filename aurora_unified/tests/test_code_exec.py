"""Product code execution (code_exec.py) and the worker op code.run.

PLUMBING tests (fake runner): validation, refusal when no sandbox is configured, the functional probe (a sandbox whose canary
reports any missing isolation is refused), limits forwarded, worker status codes and lock class. They are NOT isolation evidence.
ISOLATION part (class RealSandbox): runs only with CODE_SANDBOX_TEST=<path to a sandbox module>, e.g. ops/bench/sandbox.py, on
Linux. It goes through code_exec and the real worker op. Do not run it while a benchmark grades code: every sandbox run shares
one uid and its process cap.
"""
import json, os, socket, subprocess, sys, time, unittest, urllib.error, urllib.request
from pathlib import Path
import p2_env  # noqa: F401

AU = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AU))
import code_exec as C

GOOD = {"outside_uid_not_root": True, "only_loopback": True, "no_outbound": True, "protected_paths_hidden": True}


def fake(checks=GOOD, calls=None):
    def run(code, timeout, mem_mb):
        if calls is not None: calls.append((code, timeout, mem_mb))
        if "PROTECTED = " in code: return {"status": "ok", "rc": 0, "stdout": json.dumps(checks) + "\n", "stderr": "", "seconds": 0.1}
        return {"status": "ok", "rc": 0, "stdout": "42\n", "stderr": "", "seconds": 0.1, "extra": "dropped"}
    return run


class Plumbing(unittest.TestCase):
    def tearDown(self): C.set_runner(None)

    def test_wasi_backend_needs_wasi_checks(self):
        wasi_ok = {"wasi_guest": True, "no_host_root": True, "no_outbound": True, "protected_paths_hidden": True}
        for checks, ok in [(wasi_ok, True), ({**wasi_ok, "wasi_guest": False}, False), ({**wasi_ok, "no_outbound": False}, False),
                           (GOOD, False)]:          # Linux namespace checks do not stand in for a WASI guest
            r = fake(checks); r.isolation = "wasi"; C.set_runner(r)
            self.assertEqual(C.probe(force=True)["ok"], ok, checks)

    def test_backend_cannot_shrink_checks(self):
        r = fake({"no_outbound": True, "protected_paths_hidden": True}); r.required_checks = ("no_outbound",); C.set_runner(r)
        self.assertFalse(C.probe(force=True)["ok"])

    def test_validation(self):
        for code, t, m in [("", 5, 256), ("   ", 5, 256), (None, 5, 256), ("x\x00", 5, 256), ("x" * (C.MAX_CODE + 1), 5, 256),
                           ("print(1)", 0, 256), ("print(1)", C.MAX_TIMEOUT + 1, 256), ("print(1)", "a", 256),
                           ("print(1)", 5, 32), ("print(1)", 5, C.MAX_MEM_MB + 1)]:
            with self.assertRaises(C.CodeError, msg=(str(code)[:20], t, m)): C.validate(code, t, m)

    def test_no_sandbox_configured_is_unavailable(self):
        old = os.environ.pop("AUA_CODE_SANDBOX", None)
        try:
            C.set_runner(None)
            self.assertFalse(C.status()["available"])
            with self.assertRaisesRegex(RuntimeError, "unavailable"): C.execute("print(1)")
        finally:
            if old is not None: os.environ["AUA_CODE_SANDBOX"] = old

    def test_probe_refuses_each_missing_isolation(self):
        for k in GOOD:
            C.set_runner(fake(dict(GOOD, **{k: False})))
            p = C.probe()
            self.assertFalse(p["ok"], k); self.assertIn(k, p["reason"])
            with self.assertRaises(RuntimeError): C.execute("print(1)")

    def test_probe_refuses_broken_sandbox(self):
        C.set_runner(lambda code, timeout, mem_mb: {"status": "error", "rc": 1, "stdout": "", "stderr": "unshare: denied", "seconds": 0})
        self.assertFalse(C.probe()["ok"]); self.assertIn("unshare: denied", C.probe()["reason"])
        def boom(code, timeout, mem_mb): raise OSError("no setpriv")
        C.set_runner(boom)
        self.assertFalse(C.probe()["ok"])

    def test_canary_gets_protected_paths(self):
        calls = []; C.set_runner(fake(calls=calls)); C.probe()
        self.assertIn(str(AU), calls[0][0])

    def test_execute_forwards_limits_and_filters_result(self):
        calls = []; C.set_runner(fake(calls=calls))
        r = C.execute("print(6*7)", timeout=3, mem_mb=128)
        self.assertEqual(r, {"status": "ok", "rc": 0, "stdout": "42\n", "stderr": "", "seconds": 0.1})
        self.assertEqual(calls[-1], ("print(6*7)", 3.0, 128))


def free():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


class WorkerOp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port, cls.tok = free(), "s" * 43
        env = {k: v for k, v in os.environ.items() if not k.startswith("AUA_")}
        env.update(AUA_WORKER_TOKEN=cls.tok, AUA_WORKER_PORT=str(cls.port), AUA_DATA=os.environ["AUA_DATA"], AUA_LOGS=os.environ["AUA_LOGS"])
        if os.environ.get("CODE_SANDBOX_TEST"): env["AUA_CODE_SANDBOX"] = os.environ["CODE_SANDBOX_TEST"]
        cls.real = bool(os.environ.get("CODE_SANDBOX_TEST"))
        cls.p = subprocess.Popen([sys.executable, "-B", str(AU / "worker.py")], cwd=str(AU), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try: urllib.request.urlopen("http://127.0.0.1:%d/health" % cls.port, timeout=1); break
            except OSError: time.sleep(0.1)

    @classmethod
    def tearDownClass(cls): cls.p.terminate(); cls.p.wait(5)

    def run_op(self, op, **params):
        req = urllib.request.Request("http://127.0.0.1:%d/run" % self.port, data=json.dumps({"op": op, "params": params}).encode(),
                                     headers={"X-Worker-Token": self.tok, "Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=90) as f: return f.status, json.loads(f.read())
        except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")

    def test_invalid_code_is_422(self):
        code, body = self.run_op("code.run", code="", timeout=5)
        self.assertEqual(code, 422, body)
        code, body = self.run_op("code.run", code="print(1)", timeout=999)
        self.assertEqual(code, 422, body)

    def test_status_has_code_class(self):
        code, body = self.run_op("status")
        self.assertEqual(code, 200)
        self.assertIn("code", body["result"]["jobs"]["by_class"])
        self.assertEqual(body["result"]["engines"]["code"]["available"], self.real)

    def test_unavailable_is_explicit_failure(self):
        if self.real: self.skipTest("sandbox configured")
        code, body = self.run_op("code.run", code="print(1)", timeout=5)
        self.assertEqual(code, 500, body); self.assertIn("unavailable", body["detail"]); self.assertNotIn("result", body)

    def test_gateway_gpu_lane_excludes_code(self):
        import lane
        self.assertNotIn("code.run", lane.WORKER_GPU_OPS)


@unittest.skipUnless(os.environ.get("CODE_SANDBOX_TEST") and sys.platform.startswith("linux"), "isolation test: set CODE_SANDBOX_TEST")
class RealSandbox(unittest.TestCase):
    """Isolation through code_exec (not the grader directly)."""
    @classmethod
    def setUpClass(cls):
        os.environ["AUA_CODE_SANDBOX"] = os.environ["CODE_SANDBOX_TEST"]; C.set_runner(None)

    def run_(self, code, **kw): return C.execute(code, **kw)

    def test_probe_passes(self):
        p = C.probe(force=True); self.assertTrue(p["ok"], p)

    def test_runs(self):
        self.assertEqual(self.run_("print(6*7)")["stdout"].strip(), "42")

    def test_repo_and_data_invisible(self):
        r = self.run_("import os;print([os.path.exists(p) for p in %r])" % C.protected_paths())
        self.assertNotIn("True", r["stdout"], r)

    def test_no_network(self):
        r = self.run_("import socket\ntry:\n socket.create_connection(('1.1.1.1',443),timeout=2);print('NET')\nexcept Exception: print('nonet')")
        self.assertEqual(r["stdout"].strip(), "nonet", r)

    def test_environment_empty_of_secrets(self):
        r = self.run_("import os;print(sorted(k for k in os.environ if 'TOKEN' in k or 'KEY' in k or 'PROXY' in k.upper() or k.startswith('AUA_')))")
        self.assertEqual(r["stdout"].strip(), "[]", r)

    def test_timeout_kills_sleeper(self):
        t0 = time.monotonic(); r = self.run_("import time;time.sleep(100)", timeout=2)
        self.assertEqual(r["status"], "timeout"); self.assertLess(time.monotonic() - t0, 10)

    def test_memory_cap(self):
        r = self.run_("x=bytearray(900*2**20);print('big')", mem_mb=128)
        self.assertNotEqual(r["stdout"].strip(), "big", r)


if __name__ == "__main__":
    unittest.main()
