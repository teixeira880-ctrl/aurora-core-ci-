"""Public slice for reason-v1: ids only (the item text stays in the downloaded datasets, see ops/bench/general/fetch_data).

16 gsm8k and 8 mbpp items drawn with a fixed seed from the items NOT in sample_calib / sample_heldout / sample_n20.
load_public(data_dir) turns them into reason-v1 items (gsm8k -> number, mbpp -> code with the dataset's tests).
Usage: make_public.py DATA_DIR OUT.json
"""
import json, random, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SEED, N = 20261211, {"gsm8k": 16, "mbpp": 8}


def used():
    out = set()
    for f in ("sample_calib.json", "sample_heldout.json", "sample_n20.json"):
        s = json.loads((HERE.parent / "general" / f).read_text())
        for ids in s["suites"].values(): out.update(ids)
    return out


def make(data_dir, out):
    u, sel = used(), {}
    for suite, n in N.items():
        ids = sorted(json.loads(l)["id"] for l in open(Path(data_dir) / (suite + ".jsonl")) if json.loads(l)["id"] not in u)
        sel[suite] = sorted(random.Random(SEED).sample(ids, n))
    json.dump({"seed": SEED, "excluded": ["sample_calib", "sample_heldout", "sample_n20"], "suites": sel}, open(out, "w"), indent=1)
    print({k: len(v) for k, v in sel.items()}, "overlap with used:", sum(i in u for v in sel.values() for i in v))


def _gsm_answer(a):
    return a.replace(",", "").strip()


def load_public(data_dir, spec=HERE / "public_v1.json"):
    sel = json.loads(Path(spec).read_text())["suites"]; items = []
    rows = {s: {json.loads(l)["id"]: json.loads(l) for l in open(Path(data_dir) / (s + ".jsonl"))} for s in sel}
    for i in sel["gsm8k"]:
        r = rows["gsm8k"][i]
        items.append({"id": i, "split": "public", "domain": "math", "structure": "gsm8k", "question": r["question"], "answer_type": "number",
                      "answerable": True, "solution": "from fractions import Fraction\ndef solve():\n    return Fraction(%r)\n" % _gsm_answer(r["answer"])})
    for i in sel["mbpp"]:
        r = rows["mbpp"][i]; fn = re.match(r"assert\s+(\w+)\s*\(", r["test_list"][0]).group(1)
        items.append({"id": i, "split": "public", "domain": "programming", "structure": "mbpp", "question": r["prompt"] + "\nThe function must be named `%s` and pass, e.g.: %s" % (fn, r["test_list"][0]),
                      "answer_type": "code", "answerable": True, "function_name": fn,
                      "solution": "\n".join(r.get("test_imports") or []) + "\n" + r["canonical"] + "\nref = %s\nTESTS = %r\n" % (fn, list(r["test_list"]))})
    return items


if __name__ == "__main__":
    make(*sys.argv[1:3])
