"""Run every item's solution program and write the oracles (reason-v1). Prints only counts, never item text.

number -> exact Fraction (as "p/q") and float; choice -> letter; unanswerable -> "SEM_DADOS"; code -> number of TESTS that
pass against `ref` (must be all). Usage: make_oracles.py SET.jsonl OUT.json
"""
import json, sys
from collections import Counter
from fractions import Fraction


def oracle(item):
    ns = {}
    exec(item["solution"], ns)                     # trusted: written by the set authors, run once to build oracles
    if item["answer_type"] == "code":
        ns[item["function_name"]] = ns["ref"]
        ok = 0
        for t in ns["TESTS"]:
            exec(t, ns); ok += 1
        return {"tests": len(ns["TESTS"]), "tests_pass": ok}
    v = ns["solve"]()
    if not item["answerable"]:
        assert v == "SEM_DADOS", item["id"]
        return {"answer": "SEM_DADOS"}
    if item["answer_type"] == "choice":
        assert v in ("A", "B", "C", "D"), item["id"]
        return {"answer": v}
    f = Fraction(v)
    return {"answer": "%d/%d" % (f.numerator, f.denominator), "float": float(f)}


def main(src, out):
    items = [json.loads(l) for l in open(src, encoding="utf-8") if l.strip()]
    res = {it["id"]: oracle(it) for it in items}
    dom = Counter(it["domain"] for it in items); un = Counter(it["domain"] for it in items if not it["answerable"])
    struct = Counter((it["split"] if "split" in it else "", it["structure"]) for it in items)
    json.dump(res, open(out, "w"), indent=1, sort_keys=True)
    print(json.dumps({"items": len(items), "per_domain": dict(dom), "unanswerable": dict(un), "max_per_structure": max(struct.values()),
                      "code_all_pass": all(r.get("tests") == r.get("tests_pass") for r in res.values() if "tests" in r)}))


if __name__ == "__main__":
    main(*sys.argv[1:3])
