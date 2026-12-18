"""Build aurora_unified/data/route_table.json from MEASURED calibration results, and evaluate the router on the HELD-OUT sample.

Decision rule (pre-registered: committed before any aurora-pro result was looked at, 2026-12-09):
- Targets: each model alias ("aurora-fast", "aurora-pro") answering directly, and, for math, the exact lane "exact:<alias>"
  (the model writes an arithmetic program, aurora_unified/exactmath.py computes it).
- Category -> suites: code -> humaneval + mbpp; math -> gsm8k (direct) / gsm8k_exact (exact lane); knowledge -> mmlu +
  arc_challenge. chat has no benchmark: it keeps the default order.
- Baseline target = the current product behaviour: "aurora-pro" direct.
- A category's first target changes from the baseline ONLY IF another target is better on the calibration items of that
  category, paired item by item, with exact McNemar p < 0.05. Among several such targets, the one with the most correct
  answers wins (then the smaller p). Otherwise the baseline stays first. Remaining targets follow by accuracy.
- Cost is NOT used to move traffic to a weaker target (no non-inferiority claim is possible at these sample sizes).
Held-out evaluation: each held-out item is classified by router.classify() from its raw text (as a user would send it); the
router's answer for that item is the measured answer of the target its category routes to. Compared paired with
always-baseline, always-fast and always-pro.

Usage: build_route_table.py --data DIR --calib RESULTS_DIR --heldout RESULTS_DIR [--write] [--json out.json]
"""
import argparse, json, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent)); sys.path.insert(0, str(ROOT / "aurora_unified"))
import report as R
import classifier_eval as CE
import router

ARM_MODEL = {"direct-fast": "aurora-fast", "direct-pro": "aurora-pro"}
CATEGORY_SUITES = {"code": {"direct": ["humaneval", "mbpp"]}, "math": {"direct": ["gsm8k"], "exact": ["gsm8k_exact"]},
                   "knowledge": {"direct": ["mmlu", "arc_challenge"]}}
BASELINE = "aurora-pro"
ALPHA = 0.05


def outcomes(rows):
    """-> {target: {(suite_base, id): correct}} per category, where suite_base is the dataset the item comes from."""
    res = {}
    for r in rows:
        model = ARM_MODEL.get(r["arm"])
        if not model: continue
        if r["suite"] == "gsm8k_exact": target, base = "exact:" + model, "gsm8k"
        else: target, base = model, r["suite"]
        res.setdefault(target, {})[(base, r["id"])] = bool(r["correct"])
    return res


def category_items(cat):
    s = CATEGORY_SUITES[cat]; return set(sum(s.values(), []))


def target_suites(cat, target):
    s = CATEGORY_SUITES[cat]; return s.get("exact", []) if target.startswith("exact:") else s["direct"]


def decide(res):
    table = {"version": "measured-" + time.strftime("%Y%m%d"), "default": [BASELINE, "aurora-fast"], "routes": {}, "decisions": {}}
    for cat in CATEGORY_SUITES:
        bases = {("gsm8k" if s == "gsm8k_exact" else s) for s in category_items(cat)}
        cands = [t for t in res if any(k[0] in bases for k in res[t]) and (not t.startswith("exact:") or "exact" in CATEGORY_SUITES[cat])]
        if BASELINE not in cands: continue
        base_items = {k: v for k, v in res[BASELINE].items() if k[0] in bases}
        stats = {}
        for t in cands:
            ti = {k: v for k, v in res[t].items() if k[0] in bases}; common = sorted(set(ti) & set(base_items))
            oa = sum(ti[k] and not base_items[k] for k in common); ob = sum(base_items[k] and not ti[k] for k in common)
            stats[t] = {"n": len(common), "correct": sum(ti[k] for k in common), "only_target": oa, "only_baseline": ob,
                        "p_vs_baseline": round(R.mcnemar_exact(oa, ob), 4) if t != BASELINE else None}
        better = [t for t in cands if t != BASELINE and stats[t]["only_target"] > stats[t]["only_baseline"] and stats[t]["p_vs_baseline"] < ALPHA]
        first = sorted(better, key=lambda t: (-stats[t]["correct"], stats[t]["p_vs_baseline"]))[0] if better else BASELINE
        rest = sorted([t for t in cands if t != first], key=lambda t: -stats[t]["correct"])
        basis = ("calibration n=%d: %s beats %s (%d vs %d discordant, McNemar p=%.4f)" % (stats[first]["n"], first, BASELINE,
                 stats[first]["only_target"], stats[first]["only_baseline"], stats[first]["p_vs_baseline"]) if first != BASELINE
                 else "calibration: no target significantly better than %s (alpha %.2f); baseline kept" % (BASELINE, ALPHA))
        table["routes"][cat] = {"models": [first] + rest, "basis": basis}; table["decisions"][cat] = stats
    return table


def evaluate(table, res, data):
    """Held-out: router vs fixed policies, paired on the same items."""
    items = {}
    for suite in CE.EXPECT:
        with open(Path(data) / (suite + ".jsonl"), encoding="utf-8") as f:
            for it in map(json.loads, f): items[(suite, it["id"])] = it
    keys = sorted(set.intersection(*[set(v) for t, v in res.items() if not t.startswith("exact:")]))
    def answer(policy, k):
        if policy == "router":
            cat, _ = router.classify(CE.text(k[0], items[k]))
            for t in (table["routes"].get(cat) or {}).get("models") or table["default"]:
                if k in res.get(t, {}): return res[t][k], t      # exact-lane results are keyed by the same (dataset, id)
            return res[BASELINE][k], BASELINE
        return res[policy][k], policy
    out = {"n": len(keys), "policies": {}, "paired_vs_router": {}, "by_suite": {}}
    rv = {k: answer("router", k) for k in keys}
    for pol in ["router", "aurora-pro", "aurora-fast"]:
        v = {k: (rv[k][0] if pol == "router" else answer(pol, k)[0]) for k in keys}
        c = sum(v.values()); lo, hi = R.wilson(c, len(keys))
        out["policies"][pol] = {"correct": c, "accuracy": round(c / len(keys), 4), "wilson95": [round(lo, 4), round(hi, 4)]}
        for suite in CE.EXPECT:
            ks = [k for k in keys if k[0] == suite]
            out["by_suite"].setdefault(suite, {})[pol] = sum(v[k] for k in ks)
        if pol != "router":
            a = sum(rv[k][0] and not v[k] for k in keys); b = sum(v[k] and not rv[k][0] for k in keys)
            out["paired_vs_router"][pol] = {"only_router": a, "only_policy": b, "mcnemar_p": round(R.mcnemar_exact(a, b), 4)}
    out["targets_used"] = {t: sum(1 for k in keys if rv[k][1] == t) for t in set(x[1] for x in rv.values())}
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--data", required=True); ap.add_argument("--calib", required=True)
    ap.add_argument("--heldout"); ap.add_argument("--write", action="store_true"); ap.add_argument("--json")
    a = ap.parse_args()
    table = decide(outcomes(R.load(a.calib, a.data)))
    table["evidence"] = {"protocol": R.P.PROTOCOL, "calibration": str(a.calib), "rule": "pre-registered, see ops/bench/general/build_route_table.py"}
    print(json.dumps({c: r for c, r in table["routes"].items()}, indent=1))
    result = {"table": table}
    if a.heldout:
        result["heldout"] = evaluate(table, outcomes(R.load(a.heldout, a.data)), a.data); print(json.dumps(result["heldout"], indent=1))
    if a.write:
        (ROOT / "aurora_unified" / "data").mkdir(exist_ok=True)
        (ROOT / "aurora_unified" / "data" / "route_table.json").write_text(json.dumps(table, indent=1) + "\n")
    if a.json: Path(a.json).write_text(json.dumps(result, indent=1) + "\n")


if __name__ == "__main__":
    main()
