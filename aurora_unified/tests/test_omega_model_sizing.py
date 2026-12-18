"""model_sizing.py hand oracles. Run: python -B -m unittest discover -s tests -p 'test_omega_model_sizing.py'"""
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import model_sizing as ms

M = {"id": "toy", "weights_bytes": 10 * 10**9, "attention": {"groups": [
    {"kind": "full", "layers": 2, "kv_heads": 4, "head_dim": 128},
    {"kind": "sliding", "layers": 6, "kv_heads": 4, "head_dim": 128, "window": 1024}]}}


class Sizing(unittest.TestCase):
    def test_kv_hand_oracle(self):
        # full: 2*2*4*128*8192*2 = 33554432 ; sliding: 2*6*4*128*1024*2 = 12582912
        self.assertEqual(ms.kv_bytes(M["attention"], 8192)["bytes"], 46137344)
        self.assertEqual(ms.kv_bytes(M["attention"], 512)["bytes"], 2 * 2 * 4 * 128 * 512 * 2 + 2 * 6 * 4 * 128 * 512 * 2)

    def test_no_fit_claim_without_declared_overhead(self):
        p = ms.plan(M, 8192, gpus=(1,))
        r = [x for x in p["rows"] if x["profile_gb"] == 24][0]
        self.assertEqual((r["fits"], r["need_gb"], r["headroom_gb"]), ("not_claimed", "10.05", "13.95"))
        q = ms.plan(M, 8192, gpus=(1,), runtime_overhead_bytes=14 * 10**9)
        self.assertFalse([x for x in q["rows"] if x["profile_gb"] == 24][0]["fits"])
        self.assertTrue([x for x in q["rows"] if x["profile_gb"] == 48][0]["fits"])

    def test_compressed_attention_not_estimated(self):
        m = dict(M, attention={"groups": [{"kind": "compressed", "layers": 40}]})
        p = ms.plan(m, 4096)
        self.assertIsNone(p["kv_gb"]); self.assertEqual(p["rows"][0]["fits"], "not_claimed")
        self.assertIn("40 compressed layers", p["kv_not_estimated"])


if __name__ == "__main__":
    unittest.main()
