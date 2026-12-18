"""Measure memory recall on recall_set_v1.json (executor-written set; see its 'note').

Methods: lexical = worker.recall exactly as the memory op calls it (limit 3); hybrid = semantic_recall.hybrid with bge-m3 dense
embeddings (official BAAI ONNX export, CPU onnxruntime; CLS pooling, unit norm) plus the lexical rule.
Pre-registered selection (before any hybrid run): threshold and floor are swept on the DEV set only and the pair maximising
  (lexical hits + paraphrase hits + negative abstentions) - (queries with wrong notes)
is chosen; ties go to the higher floor, then the higher threshold (more conservative). The TEST set is then run once with
the frozen pair.
Metrics per query kind: hit@3 (a gold note is returned), top-1, wrong notes returned (non-gold notes injected into the prompt),
and for negative queries the abstention rate (nothing returned is the correct result).
Usage: recall_eval.py [--set dev|test] [--method lexical|hybrid --model-dir DIR [--sweep | --threshold T --floor F]] [--json OUT]
"""
import argparse, json, os, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "aurora_unified"))


def evaluate(recall_fn, data, limit=3):
    rows = []
    for q in data["queries"]:
        r = recall_fn(dict(data["notes"]), q["q"], limit)
        got = [n["name"] for n in r.get("notes", [])]
        gold = set(q["gold"])
        rows.append({"q": q["q"], "kind": q["kind"], "gold": sorted(gold), "got": got,
                     "hit": bool(gold & set(got)) if gold else not got, "top1": (got[:1] and got[0] in gold) if gold else not got,
                     "wrong": [g for g in got if g not in gold]})
    summ = {}
    for kind in ("lexical", "paraphrase", "negative"):
        rs = [r for r in rows if r["kind"] == kind]
        summ[kind] = {"n": len(rs), "hit_at_%d" % limit if kind != "negative" else "abstained": sum(r["hit"] for r in rs),
                      "top1": sum(bool(r["top1"]) for r in rs), "queries_with_wrong_notes": sum(bool(r["wrong"]) for r in rs)}
    return summ, rows


def objective(summ):
    return (summ["lexical"]["hit_at_3"] + summ["paraphrase"]["hit_at_3"] + summ["negative"]["abstained"]
            - sum(v["queries_with_wrong_notes"] for v in summ.values()))


def onnx_embedder(model_dir):
    import numpy as np, onnxruntime as ort
    from tokenizers import Tokenizer
    tok = Tokenizer.from_file(str(Path(model_dir) / "onnx" / "tokenizer.json")); tok.enable_truncation(512)
    sess = ort.InferenceSession(str(Path(model_dir) / "onnx" / "model.onnx"), providers=["CPUExecutionProvider"])
    names = [i.name for i in sess.get_inputs()]; outs = [o.name for o in sess.get_outputs()]
    cache = {}
    def embed(texts):
        res = []
        for t in texts:
            if t not in cache:
                e = tok.encode(t); feed = {"input_ids": np.array([e.ids], dtype=np.int64), "attention_mask": np.array([e.attention_mask], dtype=np.int64)}
                if "token_type_ids" in names: feed["token_type_ids"] = np.zeros_like(feed["input_ids"])
                o = dict(zip(outs, sess.run(None, {k: v for k, v in feed.items() if k in names})))
                v = o["sentence_embedding"][0] if "sentence_embedding" in o else o[outs[0]][0][0]   # CLS pooling (bge-m3 dense)
                v = v / (np.linalg.norm(v) or 1.0); cache[t] = [float(x) for x in v]
            res.append(cache[t])
        return res
    embed.outputs = outs
    return embed


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--json"); ap.add_argument("--set", default="dev", choices=["dev", "test"])
    ap.add_argument("--method", default="lexical", choices=["lexical", "hybrid"]); ap.add_argument("--model-dir")
    ap.add_argument("--sweep", action="store_true"); ap.add_argument("--threshold", type=float); ap.add_argument("--floor", type=float)
    a = ap.parse_args()
    if a.sweep and a.set != "dev": sys.exit("the sweep is allowed on the dev set only")
    os.environ.setdefault("AUA_WORKER_TOKEN", "unused-eval-only")
    import worker
    data = json.loads((HERE / ("recall_set_v1.json" if a.set == "dev" else "recall_set_v1_test.json")).read_text(encoding="utf-8"))
    if a.method == "lexical":
        summ, rows = evaluate(worker.recall, data); method = "worker.recall (lexical)"; extra = {}
    else:
        import semantic_recall
        emb = onnx_embedder(a.model_dir)
        if a.sweep:
            grid = []
            for th in [x / 100 for x in range(40, 81, 5)]:
                for fl in [x / 100 for x in range(30, 71, 5)]:
                    if fl > th: continue
                    sm, _ = evaluate(lambda d, q, l: semantic_recall.hybrid(d, q, emb, worker.recall, l, th, fl), data)
                    grid.append({"threshold": th, "floor": fl, "objective": objective(sm), "summary": sm})
            best = sorted(grid, key=lambda g: (-g["objective"], -g["floor"], -g["threshold"]))[0]
            a.threshold, a.floor = best["threshold"], best["floor"]; extra = {"sweep": grid}
        else:
            if a.threshold is None or a.floor is None: sys.exit("--threshold and --floor are required without --sweep")
            extra = {}
        summ, rows = evaluate(lambda d, q, l: semantic_recall.hybrid(d, q, emb, worker.recall, l, a.threshold, a.floor), data)
        method = "hybrid bge-m3 onnx (threshold %.2f, floor %.2f)" % (a.threshold, a.floor)
        extra.update(threshold=a.threshold, floor=a.floor, onnx_outputs=emb.outputs)
    out = {"protocol": data["protocol"], "set": a.set, "method": method, "objective": objective(summ), "summary": summ, "rows": rows, **extra}
    print(json.dumps(summ, indent=1, ensure_ascii=False))
    if a.json: Path(a.json).write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
