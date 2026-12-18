"""Gate A closure: internal trust chain. The worker refuses any call without the gateway's token (real process, loopback)."""
import json, os, socket, subprocess, sys, time, unittest, urllib.error, urllib.request
from pathlib import Path
import p2_env  # noqa: F401

AU = Path(__file__).resolve().parents[1]


def free():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


class WorkerToken(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port, cls.tok = free(), "t" * 43
        env = {k: v for k, v in os.environ.items() if not k.startswith("AUA_")}
        env.update(AUA_WORKER_TOKEN=cls.tok, AUA_WORKER_PORT=str(cls.port), AUA_DATA=os.environ["AUA_DATA"], AUA_LOGS=os.environ["AUA_LOGS"])
        cls.p = subprocess.Popen([sys.executable, "-B", str(AU / "worker.py")], cwd=str(AU), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try: urllib.request.urlopen("http://127.0.0.1:%d/health" % cls.port, timeout=1); break
            except OSError: time.sleep(0.1)

    @classmethod
    def tearDownClass(cls): cls.p.terminate(); cls.p.wait(5)

    def post(self, headers):
        req = urllib.request.Request("http://127.0.0.1:%d/run" % self.port, data=json.dumps({"op": "table.analyze"}).encode(), headers=headers, method="POST")
        try: return urllib.request.urlopen(req, timeout=5).status
        except urllib.error.HTTPError as e: return e.code

    def test_no_or_wrong_token_is_401(self):
        self.assertEqual(self.post({"Content-Type": "application/json"}), 401)
        self.assertEqual(self.post({"X-Worker-Token": "x" * 43}), 401)
        self.assertEqual(self.post({"X-Worker-Token": ""}), 401)

    def test_worker_refuses_to_start_without_token(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("AUA_")}
        r = subprocess.run([sys.executable, "-B", str(AU / "worker.py")], cwd=str(AU), env=env, capture_output=True, text=True, timeout=20)
        self.assertNotEqual(r.returncode, 0); self.assertIn("AUA_WORKER_TOKEN required", r.stderr)


if __name__ == "__main__":
    unittest.main()
