"""Stage B: worker job classes. A slow 'gpu' job (vision) no longer blocks 'cpu' document work, and each class stays at one job.
Real worker process on loopback; the slow job is a SYNTHETIC sleep op (AUA_WORKER_TEST_OPS=1), the CPU job is the real rc_table engine."""
import base64, json, os, socket, subprocess, sys, threading, time, unittest, urllib.error, urllib.request
from pathlib import Path
import p2_env  # noqa: F401

AU = Path(__file__).resolve().parents[1]
RC = AU.parent / "experimental" / "rc575"
CSV = b"element,volume\nslab,26.6\nwall,3\nslab,26.6\n"


def free():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


class WorkerClasses(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port, cls.tok = free(), "w" * 43
        env = {k: v for k, v in os.environ.items() if not k.startswith("AUA_")}
        env.update(AUA_WORKER_TOKEN=cls.tok, AUA_WORKER_PORT=str(cls.port), AUA_DATA=os.environ["AUA_DATA"], AUA_LOGS=os.environ["AUA_LOGS"],
                   AUA_WORKER_TEST_OPS="1", AUA_RC_DIR=str(RC))
        cls.p = subprocess.Popen([sys.executable, "-B", str(AU / "worker.py")], cwd=str(AU), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try: urllib.request.urlopen("http://127.0.0.1:%d/health" % cls.port, timeout=1); break
            except OSError: time.sleep(0.1)

    @classmethod
    def tearDownClass(cls): cls.p.terminate(); cls.p.wait(5)

    def run_op(self, op, timeout=30, **params):
        req = urllib.request.Request("http://127.0.0.1:%d/run" % self.port, data=json.dumps({"op": op, "params": params}).encode(),
                                     headers={"X-Worker-Token": self.tok, "Content-Type": "application/json"}, method="POST")
        t = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as f: return f.status, json.loads(f.read()), time.monotonic() - t
        except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}"), time.monotonic() - t

    def test_cpu_job_runs_while_gpu_job_is_busy_and_each_class_stays_at_one(self):
        box = {}
        th = threading.Thread(target=lambda: box.update(r=self.run_op("_test.sleep_gpu", seconds=4))); th.start()
        time.sleep(0.8)
        st = self.run_op("status")[1]["result"]["jobs"]
        self.assertTrue(st["by_class"]["gpu"]["busy"]); self.assertFalse(st["by_class"]["cpu"]["busy"])
        code, body, took = self.run_op("table.analyze", data=base64.b64encode(CSV).decode(), operation="sum", column="volume", filter_column="element", equals="slab")
        self.assertEqual(code, 200, body); self.assertEqual(body["result"]["value"], "266/5"); self.assertLess(took, 3.0)
        code, body, _ = self.run_op("_test.sleep_gpu", seconds=1)
        self.assertEqual(code, 503); self.assertEqual(body.get("class"), "gpu"); self.assertTrue(body.get("busy"))   # still one GPU job at a time
        th.join(10); self.assertEqual(box["r"][0], 200)
        st = self.run_op("status")[1]["result"]["jobs"]
        self.assertIsNone(st["pid"]); self.assertFalse(st["by_class"]["gpu"]["busy"])

    def test_f18_huge_exponent_rejected_fast_and_science_still_exact(self):
        code, body, took = self.run_op("science.eval", operation="derivative", nodes=[0, 1, 2], values=["0", "1e10000000", "4"], point=1, order=1)
        self.assertEqual(code, 422, body); self.assertLess(took, 2.0)          # audit roadmap P3-3: was 7.35 s of CPU in-process
        code, body, _ = self.run_op("science.eval", operation="derivative", nodes=[0, 1, 2], values=[0, 1, 4], point=1, order=1)
        self.assertEqual(code, 200, body); self.assertEqual(body["result"]["value"], "2")   # now runs in a killable child process

    def test_legacy_status_shape_is_kept(self):
        jobs = self.run_op("status")[1]["result"]["jobs"]
        for k in ("pid", "cancelled", "timeouts", "completed"): self.assertIn(k, jobs)


class GatewayWorkerLanes(unittest.TestCase):
    def test_gateway_gpu_ops_match_worker_classes(self):
        import lane
        src = (AU / "worker.py").read_text(encoding="utf-8")
        start = src.index("JOB_CLASS = {"); worker_map = eval(src[start + len("JOB_CLASS = "):src.index("}", start) + 1])
        self.assertEqual(lane.WORKER_GPU_OPS, frozenset(op for op, c in worker_map.items() if c == "gpu"))
        self.assertIs(lane.worker_lane("vision.observe"), lane.worker_gpu)
        for op in ("pdf.read", "ocr.read", "table.analyze", "science.eval", "plans.inspect", "memory"): self.assertIs(lane.worker_lane(op), lane.worker)


if __name__ == "__main__":
    unittest.main()


class FracBounds(unittest.TestCase):
    def test_frac_limits(self):
        import worker
        t = time.monotonic()
        for bad in ("1e10000000", "1E-10000000", "1e 999999", "9" * 101, 1 << 600, "1e1_0000000", "1e-1_0000000", "1_0", "\u0661e5", "1.5/2"):
            with self.assertRaises(ValueError): worker.frac(bad)
        self.assertLess(time.monotonic() - t, 0.05)
        self.assertEqual(str(worker.frac("1e100")), "1" + "0" * 100); self.assertEqual(str(worker.frac("1/3")), "1/3"); self.assertEqual(str(worker.frac("0.25")), "1/4")
        for ok, want in ((" -2.5 ", "-5/2"), ("+3", "3"), (".5", "1/2"), ("5.", "5"), ("-1/4", "-1/4"), ("1e-3", "1/1000"), ("2E+2", "200"), ("1 / 3", "1/3")): self.assertEqual(str(worker.frac(ok)), want)
