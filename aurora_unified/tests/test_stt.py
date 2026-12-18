"""Speech-to-text engine (stt.py) and the worker op audio.transcribe.

Unit part: WAV parsing and refusals, no model. Worker part: real worker process on loopback, no model installed in its
environment -> explicit refusal/unavailability, own lock class. Real-inference part runs only when STT_MODEL (model dir)
and STT_WAV (a 16 kHz WAV with real speech) are set and faster_whisper is importable; it is skipped otherwise."""
import base64, json, os, socket, struct, subprocess, sys, time, unittest, urllib.error, urllib.request
from pathlib import Path
import p2_env  # noqa: F401

AU = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AU))
try:
    import numpy  # noqa: F401
    HAVE_NP = True
except ImportError: HAVE_NP = False
import stt


def wav(samples=1600, rate=16000, ch=1, tag=1, bits=16, data=None, fmt_len=16, extra=b""):
    width = bits // 8 * ch
    data = data if data is not None else b"\x00" * (samples * width)
    fmt = struct.pack("<HHIIHH", tag, ch, rate, rate * width, width, bits)[:fmt_len]
    body = b"WAVE" + b"fmt " + struct.pack("<I", len(fmt)) + fmt + extra + b"data" + struct.pack("<I", len(data)) + data
    return b"RIFF" + struct.pack("<I", len(body)) + body


@unittest.skipUnless(HAVE_NP, "numpy not installed")
class ReadWav(unittest.TestCase):
    def test_valid_formats(self):
        self.assertEqual(len(stt.read_wav(wav(1600))), 1600)
        self.assertEqual(len(stt.read_wav(wav(800, tag=3, bits=32))), 800)
        a = stt.read_wav(wav(400, ch=2, data=struct.pack("<4h", 1000, 3000, -1000, -3000) * 200))
        self.assertEqual(len(a), 400); self.assertAlmostEqual(float(a[0]), 2000 / 32768, places=5)

    def test_unknown_chunks_and_odd_padding_are_skipped(self):
        self.assertEqual(len(stt.read_wav(wav(100, extra=b"LIST" + struct.pack("<I", 3) + b"abc\x00"))), 100)

    def test_refusals_are_value_errors(self):
        bad = {"not riff": b"RIFX" + b"\x00" * 40, "too short": b"RIFF", "empty bytes": b"",
               "44.1 kHz": wav(rate=44100), "extensible tag": wav(tag=0xFFFE), "8-bit": wav(bits=8),
               "short fmt": wav(fmt_len=8), "truncated data": wav(1600)[:-10], "odd data size": wav(data=b"\x00" * 3),
               "too long": wav(samples=16000 * (stt.MAX_SECONDS + 1)), "no samples": wav(data=b""),
               "nan": wav(tag=3, bits=32, data=struct.pack("<f", float("nan")) * 10), "3 channels": wav(ch=3)}
        for name, b in bad.items():
            with self.subTest(name), self.assertRaises(ValueError): stt.read_wav(b)
        with self.assertRaises(ValueError): stt.read_wav("text")

    def test_transcribe_refuses_language_and_reports_unavailable(self):
        with self.assertRaises(ValueError): stt.transcribe(wav(), language="xx")
        old = os.environ.pop("AUA_STT_MODEL", None)
        try:
            with self.assertRaises(RuntimeError): stt.transcribe(wav())
            self.assertFalse(stt.status()["available"])
        finally:
            if old is not None: os.environ["AUA_STT_MODEL"] = old


def free():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


@unittest.skipUnless(HAVE_NP, "numpy not installed")
class WorkerOp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.port, cls.tok = free(), "s" * 43
        env = {k: v for k, v in os.environ.items() if not k.startswith("AUA_")}
        env.update(AUA_WORKER_TOKEN=cls.tok, AUA_WORKER_PORT=str(cls.port), AUA_DATA=os.environ["AUA_DATA"], AUA_LOGS=os.environ["AUA_LOGS"])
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
            with urllib.request.urlopen(req, timeout=60) as f: return f.status, json.loads(f.read())
        except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")

    def test_malformed_audio_is_422(self):
        code, body = self.run_op("audio.transcribe", data=base64.b64encode(wav(rate=8000)).decode())
        self.assertEqual(code, 422, body); self.assertIn("16000", body["detail"])
        code, body = self.run_op("audio.transcribe", data="not base64!")
        self.assertEqual(code, 422, body)

    def test_engine_absent_is_explicit_failure_not_fake_text(self):
        code, body = self.run_op("audio.transcribe", data=base64.b64encode(wav()).decode())
        self.assertEqual(code, 500, body); self.assertIn("unavailable", body["detail"]); self.assertNotIn("result", body)

    def test_status_reports_engine_and_audio_class(self):
        code, body = self.run_op("status")
        self.assertEqual(code, 200)
        self.assertFalse(body["result"]["engines"]["stt"]["available"])
        self.assertIn("audio", body["result"]["jobs"]["by_class"])

    def test_gateway_lane_is_not_the_gpu_lane(self):
        import lane
        self.assertNotIn("audio.transcribe", lane.WORKER_GPU_OPS)


@unittest.skipUnless(HAVE_NP and os.environ.get("STT_MODEL") and os.environ.get("STT_WAV"), "STT_MODEL/STT_WAV not set")
class RealInference(unittest.TestCase):
    def test_real_speech(self):
        try: import faster_whisper  # noqa: F401
        except ImportError: self.skipTest("faster_whisper not installed")
        os.environ["AUA_STT_MODEL"] = os.environ["STT_MODEL"]
        r = stt.transcribe(Path(os.environ["STT_WAV"]).read_bytes(), language="pt")
        self.assertTrue(r["text"]); self.assertGreater(r["audio_seconds"], 0)
        want = os.environ.get("STT_EXPECT_WORD")
        if want: self.assertIn(want.lower(), r["text"].lower())


@unittest.skipUnless(HAVE_NP and os.environ.get("STT_MODEL") and os.environ.get("STT_WAV"), "STT_MODEL/STT_WAV not set")
class RealWorker(unittest.TestCase):
    """Real model through the worker op, and a CPU-class job (table.analyze) served WHILE the transcription runs."""
    def test_transcribe_through_worker_does_not_block_cpu_class(self):
        import threading
        port, tok = free(), "r" * 43
        env = {k: v for k, v in os.environ.items() if not k.startswith("AUA_")}
        env.update(AUA_WORKER_TOKEN=tok, AUA_WORKER_PORT=str(port), AUA_DATA=os.environ["AUA_DATA"], AUA_LOGS=os.environ["AUA_LOGS"],
                   AUA_STT_MODEL=os.environ["STT_MODEL"], AUA_STT_THREADS="2", AUA_RC_DIR=str(AU.parent / "experimental" / "rc575"))
        p = subprocess.Popen([sys.executable, "-B", str(AU / "worker.py")], cwd=str(AU), env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(100):
                try: urllib.request.urlopen("http://127.0.0.1:%d/health" % port, timeout=1); break
                except OSError: time.sleep(0.1)
            def call(op, **params):
                req = urllib.request.Request("http://127.0.0.1:%d/run" % port, data=json.dumps({"op": op, "params": params}).encode(),
                                             headers={"X-Worker-Token": tok, "Content-Type": "application/json"}, method="POST")
                try:
                    with urllib.request.urlopen(req, timeout=180) as f: return f.status, json.loads(f.read())
                except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")
            box = {}
            th = threading.Thread(target=lambda: box.update(r=call("audio.transcribe", data=base64.b64encode(Path(os.environ["STT_WAV"]).read_bytes()).decode())))
            th.start(); time.sleep(1.0)
            busy = call("status")[1]["result"]["jobs"]["by_class"]["audio"]["busy"]
            code, body = call("table.analyze", data=base64.b64encode(b"element,volume\nslab,26.6\nwall,3\n").decode(), operation="sum", column="volume")
            th.join(180)
            self.assertTrue(busy, "transcription was not running when the CPU job was sent")
            self.assertEqual(code, 200, body)
            c2, r = box["r"]
            self.assertEqual(c2, 200, r); self.assertTrue(r["result"]["text"])
            if os.environ.get("STT_EXPECT_WORD"): self.assertIn(os.environ["STT_EXPECT_WORD"].lower(), r["result"]["text"].lower())
            print("\n[real worker] transcription %.2f s for %.2f s of audio; text: %s" % (r["seconds"], r["result"]["audio_seconds"], r["result"]["text"][:80]))
        finally: p.terminate(); p.wait(10)


if __name__ == "__main__":
    unittest.main()
