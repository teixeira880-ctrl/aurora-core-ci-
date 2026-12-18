"""Fetch the public benchmark datasets at PINNED revisions, verify them, normalise to JSONL and draw the seeded sample.

Datasets are NOT vendored in the repository: this script downloads them into --data (outside the repo by default) and writes
the item ids of the sample to `sample.json`, which IS committed, so every run grades the same items.
Safety: anonymous HTTPS download of parquet files only, generic User-Agent, no dataset loader scripts are ever executed.
Requires pyarrow (Apache-2.0) in the interpreter that runs this script; the runner and graders need only the stdlib.

Usage: python fetch.py --data DIR [--n 20] [--seed 20261209] [--record]   (--record writes sha256 values into PINS on first use)
"""
import argparse, hashlib, json, random, re, sys, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
PINS_FILE = HERE / "pins.json"
UA = "bench-fetch/1.0"


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as r: return r.read()


def _rows(path):
    import pyarrow.parquet as pq
    return pq.read_table(path).to_pylist()


LETTERS = "ABCDEFGH"


def norm_gsm8k(r, i):
    final = r["answer"].split("####")[-1].strip().replace(",", "")
    return {"id": "gsm8k-%04d" % i, "question": r["question"], "answer": final}


def norm_mmlu(r, i):
    return {"id": "mmlu-%05d" % i, "subject": r["subject"], "question": r["question"], "choices": list(r["choices"]),
            "answer": LETTERS[int(r["answer"])]}


def norm_arc(r, i):
    labels, texts = list(r["choices"]["label"]), list(r["choices"]["text"])
    key = r["answerKey"]; pos = labels.index(key)          # some items use 1-4 instead of A-D: always present as letters
    return {"id": "arc-" + r["id"], "question": r["question"], "choices": texts, "answer": LETTERS[pos]}


def norm_humaneval(r, i):
    return {"id": r["task_id"].replace("/", "-"), "prompt": r["prompt"], "test": r["test"], "entry_point": r["entry_point"],
            "canonical": r["canonical_solution"]}   # never shown to a model: used only to validate the grader


def norm_mbpp(r, i):
    return {"id": "mbpp-%d" % r["task_id"], "prompt": r["prompt"], "test_list": list(r["test_list"]),
            "test_imports": list(r.get("test_imports") or []), "canonical": r["code"]}


NORM = {"gsm8k": norm_gsm8k, "mmlu": norm_mmlu, "arc_challenge": norm_arc, "humaneval": norm_humaneval, "mbpp": norm_mbpp}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--data", required=True); ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--seed", type=int, default=20261209); ap.add_argument("--record", action="store_true")
    a = ap.parse_args(); data = Path(a.data); data.mkdir(parents=True, exist_ok=True)
    pins = json.loads(PINS_FILE.read_text()); sample = {"seed": a.seed, "n": a.n, "suites": {}}
    for name, p in pins["datasets"].items():
        raw = data / (name + ".parquet")
        if not raw.exists():
            url = "https://huggingface.co/datasets/%s/resolve/%s/%s" % (p["repo"], p["revision"], p["file"])
            raw.write_bytes(_get(url))
        h = hashlib.sha256(raw.read_bytes()).hexdigest()
        if p.get("sha256") is None and a.record: p["sha256"] = h
        if p.get("sha256") != h: sys.exit("%s: sha256 %s does not match the pin %s" % (name, h, p.get("sha256")))
        items = [NORM[name](r, i) for i, r in enumerate(_rows(raw))]; p["rows"] = len(items)
        with open(data / (name + ".jsonl"), "w", encoding="utf-8") as f:
            for it in items: f.write(json.dumps(it, ensure_ascii=False) + "\n")
        ids = sorted(it["id"] for it in items); rnd = random.Random("%d:%s" % (a.seed, name))
        sample["suites"][name] = rnd.sample(ids, min(a.n, len(ids)))
        print("%-14s rows=%-6d sha256=%s sample=%d" % (name, len(items), h[:16], len(sample["suites"][name])))
    if a.record: PINS_FILE.write_text(json.dumps(pins, indent=2) + "\n")
    (HERE / ("sample_n%d.json" % a.n)).write_text(json.dumps(sample, indent=1) + "\n")


if __name__ == "__main__":
    main()
