"""semantic_recall.hybrid with a fake embedder (plumbing). The real bge-m3 measurement is in ops/bench/memory."""
import os, sys, tempfile, unittest
from pathlib import Path
import p2_env  # noqa: F401

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("AUA_WORKER_TOKEN", "unused-test")
import semantic_recall as S
import worker

VEC = {"cão": [1, 0, 0], "animal": [0.9, 0.436, 0], "gato": [0.5, -0.866, 0], "sangue": [0, 0, 1]}


def fake_embed(texts):
    out = []
    for t in texts:
        k = next((k for k in VEC if k in t.lower()), None)
        out.append(S.normalise(VEC[k] if k else [0.1, 0.1, 0.1]))
    return out


DOCS = {"n01": "O meu cão chama-se Tejo.", "n25": "O meu tipo de sangue é O negativo."}


class Hybrid(unittest.TestCase):
    def test_paraphrase_by_cosine(self):
        r = S.hybrid(DOCS, "Qual é o nome do meu animal?", fake_embed, worker.recall, threshold=0.8, floor=0.6)
        self.assertEqual([n["name"] for n in r["notes"]], ["n01"]); self.assertFalse(r["notes"][0]["lexical"])

    def test_floor_blocks_lexical_false_friend(self):
        self.assertEqual([n["name"] for n in worker.recall(DOCS, "Como se chama o meu gato?", 3)["notes"]], ["n01"])   # lexical alone is wrong
        r = S.hybrid(DOCS, "Como se chama o meu gato?", fake_embed, worker.recall, threshold=0.8, floor=0.6)
        self.assertEqual(r["status"], "abstained")

    def test_empty_and_invalid(self):
        self.assertEqual(S.hybrid({}, "x", fake_embed, worker.recall)["status"], "abstained")
        with self.assertRaises(ValueError): S.hybrid(DOCS, "", fake_embed, worker.recall)
        with self.assertRaises(ValueError): S.hybrid(DOCS, "x", fake_embed, worker.recall, limit=9)

    def test_result_shape_has_hash_and_text(self):
        r = S.hybrid(DOCS, "o meu cão", fake_embed, worker.recall, threshold=0.8, floor=0.6)
        self.assertEqual(set(r["notes"][0]), {"name", "sha256", "cosine", "lexical", "text"})


class WorkerWiring(unittest.TestCase):
    """op_memory recall: lexical unless AUA_MEMORY_EMBED_DIR is set; an embedder failure falls back to lexical and says so."""
    OWNER = "0123456789ab"

    def setUp(self):
        self.td = tempfile.TemporaryDirectory(); self.saved = (worker.DATA, worker.MEM_EMBED_DIR, worker._EMBED)
        worker.DATA = Path(self.td.name)
        for n, t in DOCS.items(): worker.op_memory({"owner": self.OWNER, "action": "put", "name": n, "text": t})

    def tearDown(self):
        worker.DATA, worker.MEM_EMBED_DIR, worker._EMBED = self.saved; self.td.cleanup()

    def rec(self, q):
        return worker.op_memory({"owner": self.OWNER, "action": "recall", "query": q, "limit": 3})

    def test_default_is_lexical(self):
        worker.MEM_EMBED_DIR = None
        r = self.rec("Como se chama o meu gato?")
        self.assertEqual(r["engine"], "memory_recall"); self.assertEqual([n["name"] for n in r["notes"]], ["n01"])

    def test_hybrid_when_configured(self):
        worker.MEM_EMBED_DIR, worker._EMBED = "/configured", fake_embed
        r = self.rec("Como se chama o meu gato?")
        self.assertEqual(r["engine"], "memory_hybrid"); self.assertEqual(r["status"], "abstained")
        r = self.rec("Qual é o nome do meu animal?")
        self.assertEqual([n["name"] for n in r["notes"]], ["n01"])

    def test_frozen_parameters(self):
        self.assertEqual((S.THRESHOLD, S.FLOOR), (0.60, 0.60))

    def test_embedder_failure_falls_back_and_reports(self):
        def broken(texts): raise RuntimeError("onnx failed")
        worker.MEM_EMBED_DIR, worker._EMBED = "/configured", broken
        r = self.rec("o meu cão Tejo")
        self.assertEqual(r["engine"], "memory_recall"); self.assertEqual(r["semantic_error"], "RuntimeError")
        self.assertEqual([n["name"] for n in r["notes"]], ["n01"])

    def test_embedding_budget_falls_back_and_keeps_progress(self):
        calls = []
        def slow(texts): calls.extend(texts); import time; time.sleep(0.02); return fake_embed(texts)
        worker.MEM_EMBED_DIR, worker._EMBED = "/configured", slow
        saved = worker.MEM_EMBED_BUDGET; worker.MEM_EMBED_BUDGET = 0.01
        try: r = self.rec("o meu cão Tejo")
        finally: worker.MEM_EMBED_BUDGET = saved
        self.assertEqual(r["engine"], "memory_recall"); self.assertEqual(r["semantic_error"], "TimeoutError")
        self.assertTrue(calls)                                   # the texts embedded before the stop were computed (and cached)

    def test_invalid_query_still_rejected(self):
        worker.MEM_EMBED_DIR, worker._EMBED = "/configured", fake_embed
        with self.assertRaises(ValueError): self.rec("")

    def test_embedder_matches_measured_one(self):
        """The production embedder must compute what recall_eval measured: same tokenizer file, truncation, pooling and norm."""
        import inspect
        src = inspect.getsource(S.onnx_embedder)
        for frag in ('enable_truncation(512)', 'o["sentence_embedding"][0] if "sentence_embedding" in o else o[outs[0]][0][0]',
                     'v / (np.linalg.norm(v) or 1.0)', '"onnx" / "tokenizer.json"', '"onnx" / "model.onnx"'):
            self.assertIn(frag, src)
            self.assertIn(frag, (Path(__file__).resolve().parents[2] / "ops/bench/memory/recall_eval.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
