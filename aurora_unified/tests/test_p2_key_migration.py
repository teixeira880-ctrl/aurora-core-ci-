"""Gate A closure: the key-migration report is read-only, never leaks secrets and never suggests unobserved grants."""
import hashlib, json, os, sys, tempfile, unittest
from pathlib import Path
import p2_env  # noqa: F401
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import key_migration_report as kmr


class KeyMigration(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.tok = "aua_live_SECRET_" + "x" * 40
        h = hashlib.sha256(self.tok.encode()).hexdigest()
        self.keys = {"keys": [
            {"id": "k_orch", "hash": h, "label": "orq", "status": "active", "scopes": ["orchestrate"], "models": ["aurora-fast"]},
            {"id": "k_ok", "hash": "0" * 64, "label": "ok", "status": "active", "scopes": ["orchestrate", "chat"], "models": []},
            {"id": "k_idle", "hash": "1" * 64, "label": "idle", "status": "active", "scopes": ["orchestrate"], "models": []},
            {"id": "k_img", "hash": "2" * 64, "label": "img", "status": "active", "scopes": ["vision"], "models": ["aurora-fast"]}]}
        self.kp = os.path.join(self.d, "keys.json"); Path(self.kp).write_text(json.dumps(self.keys))
        ud = os.path.join(self.d, "usage"); os.mkdir(ud); self.ud = ud
        lines = [{"k": "k_orch", "p": "/v1/aurora/run", "s": 200, "en": ["chat"]}, {"k": "k_orch", "p": "/v1/aurora/run", "s": 200, "en": ["document", "extract:concrete", "concrete"]},
                 {"k": "k_ok", "p": "/v1/aurora/run", "s": 200, "en": ["chat"]}, {"k": "k_img", "p": "/v1/images/analyze", "s": 200, "en": ["image"]}]
        Path(ud, "usage-2026-12-01.jsonl").write_text("\n".join(json.dumps(x) for x in lines) + "\n")

    def test_report(self):
        before = (Path(self.kp).read_bytes(), sorted(os.listdir(self.ud)))
        r = {x["id"]: x for x in kmr.main(["--keys", self.kp, "--usage", self.ud, "--json"])}
        self.assertEqual(r["k_orch"]["verdict"], "needs_review"); self.assertEqual(r["k_orch"]["missing_scopes"], ["calc", "chat", "documents"])
        self.assertEqual(r["k_ok"]["verdict"], "unaffected")
        self.assertEqual(r["k_idle"]["verdict"], "unknown"); self.assertNotIn("suggested_patch", r["k_idle"])
        self.assertEqual(r["k_img"]["missing_models"], ["aurora-vision"]); self.assertEqual(r["k_img"]["missing_scopes"], [])
        out = json.dumps(r)
        self.assertNotIn(self.tok, out); self.assertNotIn(self.keys["keys"][0]["hash"], out); self.assertNotIn('"hash"', out)
        self.assertEqual(before, (Path(self.kp).read_bytes(), sorted(os.listdir(self.ud))), "read-only")


if __name__ == "__main__":
    unittest.main()
