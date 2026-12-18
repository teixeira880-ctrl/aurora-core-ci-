"""Hybrid memory recall: lexical (worker.recall rules) OR embedding similarity.

hybrid() is pure: the embedding function is injected (embed(list[str]) -> list[list[float]], unit-normalised). The worker uses
onnx_embedder() (bge-m3 ONNX, in-process, CPU) only when AUA_MEMORY_EMBED_DIR is set; otherwise recall stays lexical. The
embedder below is the one measured by ops/bench/memory/recall_eval.py (same tokenizer, truncation, CLS pooling, unit norm).

Rule: a note is a candidate if the lexical rule accepts it OR cosine(query, note) >= threshold. Candidates are ranked by cosine.
If the best candidate's cosine is below `floor`, nothing is returned (abstain), even if lexical matched: this is what keeps
"Como se chama o meu gato?" from recalling the dog note. threshold and floor are chosen on the dev set and frozen before the test
set is run (ops/bench/memory).
"""
import hashlib, math, threading
from collections import OrderedDict
from pathlib import Path

THRESHOLD, FLOOR = 0.60, 0.60      # chosen on the dev set, frozen, then run once on the test set (evidence/memory/README.md)


def cosine(a, b):
    return sum(x * y for x, y in zip(a, b))          # inputs are unit-normalised


def hybrid(docs, query, embed, lexical, limit=3, threshold=0.6, floor=0.45):
    if not isinstance(query, str) or not 1 <= len(query) <= 2000 or not 1 <= limit <= 5: raise ValueError("invalid query or limit")
    if not docs: return {"status": "abstained", "reason": "memory is empty", "notes": []}
    names = sorted(docs)
    vecs = embed([query] + [docs[n] for n in names])
    q, nv = vecs[0], dict(zip(names, vecs[1:]))
    lex = {n["name"] for n in lexical(docs, query, 5).get("notes", [])}
    scored = sorted(((cosine(q, nv[n]), n) for n in names), reverse=True)
    cands = [(s, n) for s, n in scored if s >= threshold or n in lex]
    cands = [(s, n) for s, n in cands if s >= floor]
    notes = [{"name": n, "sha256": hashlib.sha256(docs[n].encode("utf-8")).hexdigest(), "cosine": round(s, 4),
              "lexical": n in lex, "text": docs[n]} for s, n in cands[:limit]]
    return {"status": "evidence" if notes else "abstained", "notes": notes, **({} if notes else {"reason": "no note is close enough"})}


def normalise(v):
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [x / n for x in v]


def onnx_embedder(model_dir, cache_size=4096):
    """bge-m3 dense embeddings: tokenizer truncation 512, CLS pooling, unit norm. Bounded LRU cache keyed by sha256 of the text."""
    import numpy as np, onnxruntime as ort
    from tokenizers import Tokenizer
    tok = Tokenizer.from_file(str(Path(model_dir) / "onnx" / "tokenizer.json")); tok.enable_truncation(512)
    sess = ort.InferenceSession(str(Path(model_dir) / "onnx" / "model.onnx"), providers=["CPUExecutionProvider"])
    names = [i.name for i in sess.get_inputs()]; outs = [o.name for o in sess.get_outputs()]
    cache, lock = OrderedDict(), threading.Lock()

    def one(t):
        e = tok.encode(t); feed = {"input_ids": np.array([e.ids], dtype=np.int64), "attention_mask": np.array([e.attention_mask], dtype=np.int64)}
        if "token_type_ids" in names: feed["token_type_ids"] = np.zeros_like(feed["input_ids"])
        o = dict(zip(outs, sess.run(None, {k: v for k, v in feed.items() if k in names})))
        v = o["sentence_embedding"][0] if "sentence_embedding" in o else o[outs[0]][0][0]
        v = v / (np.linalg.norm(v) or 1.0); return [float(x) for x in v]

    def embed(texts):
        res = []
        for t in texts:
            k = hashlib.sha256(t.encode("utf-8")).hexdigest()
            with lock: v = cache.get(k)
            if v is None:
                v = one(t)
                with lock:
                    cache[k] = v
                    while len(cache) > cache_size: cache.popitem(last=False)
            else:
                with lock: cache.move_to_end(k)
            res.append(v)
        return res
    embed.outputs = outs
    return embed
