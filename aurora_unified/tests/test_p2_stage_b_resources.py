"""Stage B: compute resource contract (multi-GPU readiness). Pure data; no network, no GPU."""
import json, sys, unittest
import p2_env  # noqa: F401
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))
from server import compute_resources as cr  # noqa: E402

GPU_SERVER = {"id": "gpu-a", "kind": "openai-compatible", "url": "http://10.0.0.5:8000", "location": "lan", "max_concurrency": 8, "tasks": ["chat", "embeddings"],
              "devices": [{"id": "0", "vram_mb": 49152}, {"id": "1", "vram_mb": 49152}],
              "models": [{"alias": "aurora-pro", "vram_mb_required": 30000}, {"alias": "aurora-embed-m3", "vram_mb_required": 2000}]}
VISION = {"id": "vision-1", "kind": "ollama", "url": "http://127.0.0.1:11435", "location": "local", "max_concurrency": 1, "tasks": ["vision"],
          "devices": [{"id": "0", "vram_mb": 24576}], "models": ["aurora-vision"]}
RENTED = {"id": "rented-1", "kind": "openai-compatible", "url": "https://gpu.example.net", "location": "rented", "max_concurrency": 16, "tasks": ["chat"],
          "devices": [{"id": "0", "vram_mb": 81920}], "models": [{"alias": "aurora-pro", "vram_mb_required": 30000}], "state": "draining"}


class Contract(unittest.TestCase):
    def test_default_is_todays_single_local_server(self):
        b, err = cr.load("", max_active=1)
        self.assertIsNone(err); self.assertEqual(len(b), 1)
        self.assertEqual((b[0]["id"], b[0]["location"], b[0]["url"], b[0]["max_concurrency"]), ("local-ollama", "local", "http://127.0.0.1:11434", 1))
        self.assertEqual(cr.route(b, "aurora-fast", "chat")["id"], "local-ollama")
        self.assertIsNone(cr.route(b, "aurora-fast", "chat", {"local-ollama": 1}))          # one at a time, like the Guardian

    def test_one_server_several_gpus_several_servers_rented_and_specialised(self):
        b, err = cr.load(json.dumps([GPU_SERVER, VISION, RENTED]))
        self.assertIsNone(err)
        self.assertEqual(cr.route(b, "aurora-pro", "chat")["id"], "gpu-a")                 # rented one is draining
        self.assertEqual(cr.route(b, "aurora-vision", "vision")["id"], "vision-1")         # different models on different GPUs
        self.assertIsNone(cr.route(b, "aurora-vision", "chat"))                            # task must match, not only the model
        self.assertIsNone(cr.route(b, "aurora-fast", "chat"))                              # no silent substitution of models
        self.assertIsNone(cr.route(b, "aurora-pro", "chat", {"gpu-a": 8}))                 # full -> 503 upstream, not overcommit

    def test_least_loaded_and_degraded_only_as_last_resort(self):
        a = dict(GPU_SERVER, id="gpu-a"); c = dict(GPU_SERVER, id="gpu-c"); d = dict(GPU_SERVER, id="gpu-d", state="degraded")
        b, _ = cr.load(json.dumps([a, c, d]))
        self.assertEqual(cr.route(b, "aurora-pro", "chat", {"gpu-a": 4, "gpu-c": 1})["id"], "gpu-c")
        self.assertEqual(cr.route(b, "aurora-pro", "chat", {"gpu-a": 8, "gpu-c": 8})["id"], "gpu-d")

    def test_vram_is_never_summed(self):
        big = dict(GPU_SERVER, models=[{"alias": "aurora-pro", "vram_mb_required": 70000}])   # fits 2x48 GB only if pooled
        _, err = cr.load(json.dumps([big]))
        self.assertIn("not summed", err)
        _, err = cr.load(json.dumps([dict(GPU_SERVER, tensor_parallel=True)]))
        self.assertIn("never pooled", err)

    def test_rejections(self):
        cases = {"credentials in url": dict(VISION, url="http://user:pw@127.0.0.1:1"), "query in url": dict(VISION, url="http://127.0.0.1:1/?key=x"),
                 "local not loopback": dict(VISION, url="http://10.0.0.9:1"), "rented without https": dict(RENTED, url="http://gpu.example.net"),
                 "unknown field": dict(VISION, api_key="x"), "bad task": dict(VISION, tasks=["ocr"]), "bad concurrency": dict(VISION, max_concurrency=0),
                 "empty models": dict(VISION, models=[]), "bad state": dict(VISION, state="maybe"),
                 "models as a string": dict(VISION, models="aurora-vision"), "models missing": {k: v for k, v in VISION.items() if k != "models"}}
        for name, b in cases.items():
            backends, err = cr.load(json.dumps([b]))
            self.assertIsNotNone(err, name)
            self.assertEqual(backends[0]["id"], "local-ollama", name)                       # invalid config is never used
        _, err = cr.load(json.dumps([VISION, VISION])); self.assertIn("duplicate", err)

    def test_snapshot_hides_urls(self):
        b, _ = cr.load(json.dumps([GPU_SERVER, RENTED]))
        s = cr.snapshot(b)
        self.assertFalse(s["vram_pooling"]); self.assertNotIn("gpu.example.net", json.dumps(s)); self.assertNotIn("10.0.0.5", json.dumps(s))


if __name__ == "__main__":
    unittest.main()
