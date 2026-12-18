"""Confusion matrix of router.classify() on every item of the public datasets (rules frozen before this was run).
Text given to the classifier: what a user would send (GSM8K question; HumanEval prompt; MBPP task + first test;
MMLU/ARC question with its options). Expected: gsm8k->math, humaneval/mbpp->code, mmlu/arc_challenge->knowledge.
Usage: classifier_eval.py --data DIR [--json out.json]"""
import argparse, json, sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parents[2] / "aurora_unified"))
import protocol as P
import router

EXPECT = {"gsm8k": "math", "humaneval": "code", "mbpp": "code", "mmlu": "knowledge", "arc_challenge": "knowledge"}


def text(suite, it):
    if suite == "gsm8k": return it["question"]
    if suite == "humaneval": return it["prompt"]
    if suite == "mbpp": return it["prompt"] + "\n" + it["test_list"][0]
    return it["question"] + "\n" + "\n".join("%s. %s" % (P.LETTERS[i], c) for i, c in enumerate(it["choices"]))


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--data", required=True); ap.add_argument("--json"); a = ap.parse_args()
    res = {}
    for suite, want in EXPECT.items():
        with open(Path(a.data) / (suite + ".jsonl"), encoding="utf-8") as f: items = [json.loads(l) for l in f]
        c = Counter(router.classify(text(suite, it))[0] for it in items)
        res[suite] = {"expected": want, "n": len(items), "counts": dict(c), "accuracy": round(c[want] / len(items), 4)}
        print("%-14s n=%-6d expected=%-9s acc=%.3f %s" % (suite, len(items), want, res[suite]["accuracy"], dict(c)))
    if a.json: Path(a.json).write_text(json.dumps(res, indent=1) + "\n")


if __name__ == "__main__":
    main()
