"""Summarise benchmark results: accuracy with Wilson 95% intervals per (arm, suite), unparseable and error rates, and exact
McNemar tests between arms on the SAME items (paired). Grading is recomputed from the stored raw outputs for the text suites,
so a changed extractor is visible; code suites keep the sandbox verdict recorded at run time.

Usage: report.py --data DIR RESULTS_DIR [--json out.json]
"""
import argparse, json, math, sys
from itertools import combinations
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import protocol as P


def wilson(k, n, z=1.959964):
    if n == 0: return (0.0, 0.0)
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def mcnemar_exact(b, c):
    """Two-sided exact binomial test on the discordant pairs (b: only A right, c: only B right)."""
    n = b + c
    if n == 0: return 1.0
    k = min(b, c); p = sum(math.comb(n, i) for i in range(0, k + 1)) / 2 ** n
    return min(1.0, 2 * p)


def load(results, data):
    items = {}
    rows = []
    for f in sorted(p for p in Path(results).glob("*.jsonl") if not p.name.endswith(".errors.jsonl")):
        for r in map(json.loads, f.read_text().splitlines()):
            if r["suite"] in ("mmlu", "arc_challenge", "gsm8k", "gsm8k_exact") and r["error"] is None:
                base = P.DATA_OF.get(r["suite"], r["suite"])
                if base not in items:
                    with open(Path(data) / (base + ".jsonl"), encoding="utf-8") as fh: items[base] = {i["id"]: i for i in map(json.loads, fh)}
                r.update(P.grade(r["suite"], items[base][r["id"]], r["output"]))
            elif r["suite"] in ("humaneval", "mbpp") and r["error"] is None and r.get("protocol") != P.PROTOCOL:
                base = r["suite"]                            # graded by an older protocol: re-execute the stored output now
                if base not in items:
                    with open(Path(data) / (base + ".jsonl"), encoding="utf-8") as fh: items[base] = {i["id"]: i for i in map(json.loads, fh)}
                import sandbox
                r.update(P.grade(base, items[base][r["id"]], r["output"], sandbox.run)); r["regraded_from"] = r.get("protocol"); r["protocol"] = P.PROTOCOL
            rows.append(r)
    return rows


def summarise(rows):
    out = {"by_arm_suite": [], "paired": []}
    keys = sorted({(r["arm"], r["suite"]) for r in rows})
    for arm, suite in keys:
        rs = [r for r in rows if r["arm"] == arm and r["suite"] == suite]; n = len(rs); k = sum(r["correct"] for r in rs)
        lo, hi = wilson(k, n); secs = [r["seconds"] for r in rs if r["seconds"]]
        toks = [r["usage"].get("completion_tokens") for r in rs if r.get("usage", {}).get("completion_tokens")]
        out["by_arm_suite"].append({"arm": arm, "suite": suite, "n": n, "correct": k, "accuracy": round(k / n, 3) if n else None,
                                    "wilson95": [round(lo, 3), round(hi, 3)], "unparseable": sum(not r["parsed"] for r in rs),
                                    "errors": sum(r["error"] is not None for r in rs), "truncated": sum(r.get("finish") == "length" for r in rs),
                                    "median_seconds": sorted(secs)[len(secs) // 2] if secs else None,
                                    "mean_completion_tokens": round(sum(toks) / len(toks), 1) if toks else None})
    arms = sorted({r["arm"] for r in rows})
    for suite in sorted({r["suite"] for r in rows}):
        for a, b in combinations(arms, 2):
            A = {r["id"]: r["correct"] for r in rows if r["arm"] == a and r["suite"] == suite}
            B = {r["id"]: r["correct"] for r in rows if r["arm"] == b and r["suite"] == suite}
            common = sorted(set(A) & set(B))
            if not common: continue
            only_a = sum(A[i] and not B[i] for i in common); only_b = sum(B[i] and not A[i] for i in common)
            out["paired"].append({"suite": suite, "a": a, "b": b, "n": len(common), "only_a": only_a, "only_b": only_b,
                                  "mcnemar_p": round(mcnemar_exact(only_a, only_b), 4)})
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--data", required=True); ap.add_argument("results"); ap.add_argument("--json")
    a = ap.parse_args(); s = summarise(load(a.results, a.data))
    print("%-14s %-14s %4s %6s  %-13s %5s %4s %4s %7s %6s" % ("arm", "suite", "n", "acc", "wilson95", "unprs", "err", "trnc", "med_s", "tok"))
    for r in s["by_arm_suite"]:
        print("%-14s %-14s %4d %6.3f  [%.3f,%.3f] %5d %4d %4d %7s %6s" % (r["arm"], r["suite"], r["n"], r["accuracy"] or 0, *r["wilson95"],
              r["unparseable"], r["errors"], r["truncated"], r["median_seconds"], r["mean_completion_tokens"]))
    for p in s["paired"]:
        print("paired %-13s %s vs %s: n=%d only_a=%d only_b=%d McNemar p=%.4f" % (p["suite"], p["a"], p["b"], p["n"], p["only_a"], p["only_b"], p["mcnemar_p"]))
    if a.json: Path(a.json).write_text(json.dumps(s, indent=1) + "\n")


if __name__ == "__main__":
    main()
