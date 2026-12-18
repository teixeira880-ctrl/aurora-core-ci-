"""POST HOC (not pre-registered) paired comparison of two recall result files on the same set.

Per query success: positive query -> a gold note in the results and no wrong note; negative query -> nothing returned.
Exact two-sided McNemar on the discordant pairs. The pre-registered metric is the objective in each file (recall_eval.py).
Usage: paired_posthoc.py A.json B.json
"""
import json, sys
from math import comb


def ok(r): return (not r["got"]) if r["kind"] == "negative" else (r["hit"] and not r["wrong"])


def main(a, b):
    ra, rb = json.load(open(a))["rows"], json.load(open(b))["rows"]
    assert [r["q"] for r in ra] == [r["q"] for r in rb], "different query sets"
    oa = sum(ok(x) and not ok(y) for x, y in zip(ra, rb)); ob = sum(ok(y) and not ok(x) for x, y in zip(ra, rb)); n = oa + ob
    p = min(1.0, 2 * sum(comb(n, k) for k in range(min(oa, ob) + 1)) / 2 ** n) if n else 1.0
    print(json.dumps({"analysis": "post hoc", "n": len(ra), "success_a": sum(map(ok, ra)), "success_b": sum(map(ok, rb)),
                      "only_a": oa, "only_b": ob, "mcnemar_exact_p": round(p, 5)}, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:3])
