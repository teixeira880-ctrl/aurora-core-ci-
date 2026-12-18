"""reason-v1.1 report (PROTOCOL.md). Rescores every stored reply with score.py (code items keep their stored sandbox grade),
substitutes the plain record where an engine arm is not applicable (declared), evaluates the offline policies, and runs the
single primary test. Usage: report.py --res DIR --split calib|heldout [--policy NAME] [--domains a,b] [--json OUT]"""
import argparse, json, math, statistics, sys
from fractions import Fraction
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import score

QUANT = ("math", "engineering", "finance", "interpretation")


def wilson(k, n, z=1.96):
    if not n: return (0.0, 0.0)
    p = k / n; d = 1 + z * z / n; c = p + z * z / (2 * n); h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (round((c - h) / d, 3), round((c + h) / d, 3))


def binom_one_sided(k, n):
    """P(X >= k), X ~ Bin(n, 1/2): exact one-sided McNemar on discordant pairs."""
    return sum(math.comb(n, i) for i in range(k, n + 1)) / 2 ** n if n else 1.0


def load(res, arm, split):
    f = Path(res) / ("%s.%s.jsonl" % (arm, split))
    return {r["id"]: r for r in map(json.loads, f.read_text(encoding="utf-8").splitlines())} if f.exists() else {}


REGRADE_CODE, _CODE_CACHE = False, {}


def regrade(item, oracle, rec):
    if item["answer_type"] == "code":
        if not REGRADE_CODE: return rec["grade"]
        k = (item["id"], rec["reply"])
        if k not in _CODE_CACHE:
            import sandbox
            _CODE_CACHE[k] = score.grade(item, oracle, rec["reply"], sandbox.run)
        return _CODE_CACHE[k]
    return score.grade(item, oracle, rec["reply"])


def value_of(item, oracle, reply):
    g = score.grade(item, oracle, reply)
    line = score.answer_line(reply)
    if line is None: return None
    if g.get("value") == "SEM_DADOS": return "SEM_DADOS"
    return score.parse_number(line) if item["answer_type"] == "number" else g.get("value")


ABST = "RESPOSTA: SEM_DADOS"


def policies(item, oracle, plain, eng):
    """Offline policies over stored records -> reply text. Fixed on calib, frozen before held-out (PROTOCOL A1/A7)."""
    if eng is None or eng.get("not_applicable"): return {p: plain["reply"] for p in POLICIES}
    pv = value_of(item, oracle, plain["reply"])
    ev = Fraction(eng["value"]) if eng.get("decision") == "answer" else None
    agree = ev is not None and isinstance(pv, Fraction) and score.close(pv, ev)
    out = {"engine": eng["reply"]}
    out["engine_or_plain"] = eng["reply"] if eng["decision"] in ("answer", "abstain_model") else plain["reply"]
    out["verify_strict"] = eng["reply"] if agree else ABST
    out["verify_or_plain"] = (eng["reply"] if agree else ABST) if ev is not None else (ABST if eng["decision"] == "abstain_model" else plain["reply"])
    # tiered (added in calibration, after iteration 2): soft checks (unit annotations) are noisy labels -> verify by agreement
    ch = eng.get("checks") or {}
    hard = any(ch.get(k) for k in HARD); soft = any(ch.get(k) for k in SOFT)
    fv = Fraction(eng["value"]) if eng.get("value") not in (None, "") else None
    soft_agree = fv is not None and isinstance(pv, Fraction) and score.close(pv, fv)
    if eng["decision"] == "answer": t = eng["reply"]
    elif eng["decision"] == "abstain_model": t = ABST
    elif fv is not None and not hard and soft: t = "RESPOSTA: %s" % eng["value"] if soft_agree else ABST
    else: t = None
    # tiered_verify (calibration, after the gsm8k probe): any engine value (passed or soft-only) is delivered only when it agrees
    # with the independent plain answer; disagreement -> abstain; model abstention -> abstain; no value or hard failure -> plain
    if eng["decision"] == "abstain_model": tv = ABST
    elif fv is not None and not hard: tv = "RESPOSTA: %s" % eng["value"] if soft_agree else ABST
    else: tv = plain["reply"]
    out["tiered_verify"] = tv
    out["tiered_abstain"] = t if t is not None else ABST
    out["tiered_plain"] = t if t is not None else plain["reply"]
    return out


HARD, SOFT = ("parse", "eval", "grounded", "constants", "used", "sign"), ("units", "asked")
POLICIES = ("engine", "engine_or_plain", "verify_strict", "verify_or_plain", "tiered_abstain", "tiered_plain", "tiered_verify")


def summarize(rows):
    n = len(rows); c = sum(r == "correct" for r in rows); a = sum(r == "abstained" for r in rows); w = sum(r == "wrong" for r in rows)
    return {"n": n, "correct": c, "abstained": a, "wrong": w, "acc_ci": wilson(c, n), "wrong_ci": wilson(w, n)}


def pct(xs, q):
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(q * len(xs)))], 1) if xs else None


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--res"); ap.add_argument("--split"); ap.add_argument("--domains")
    ap.add_argument("--policy", required=True); ap.add_argument("--primary", action="store_true"); ap.add_argument("--engine-arm", default="engine"); ap.add_argument("--json")
    ap.add_argument("--data"); ap.add_argument("--regrade-code", action="store_true")
    a = ap.parse_args()
    global REGRADE_CODE; REGRADE_CODE = a.regrade_code
    sys.path.insert(0, str(HERE.parent))
    items, oracles = [], {}
    for sp in a.split.split(","):      # PROTOCOL v1.2: the primary pools heldout + public (number items only, --primary)
        if sp in ("public", "probe"):
            import make_public, make_oracles
            its = make_public.load_public(a.data, **({"spec": HERE / "probe_v1.json"} if sp == "probe" else {}))
            oracles.update({i["id"]: make_oracles.oracle(i) for i in its})
        else:
            its = [json.loads(l) for l in open(HERE / ("%s_v1.jsonl" % sp), encoding="utf-8") if l.strip()]
            oracles.update(json.loads((HERE / ("%s_v1_oracles.json" % sp)).read_text()))
        items += [dict(i, _split=sp) for i in its]
    doms = a.domains.split(",") if a.domains else None
    items = [i for i in items if (not doms or i["domain"] in doms) and (not a.primary or (i["answer_type"] == "number" and i["domain"] in QUANT))]
    recs = {arm: {k: v for sp in a.split.split(",") for k, v in load(a.res, arm, sp).items()} for arm in ("plain", "agent", "engine", "engine_tools")}
    # descriptive variant (not pre-registered): a non-answered agent run falls back to the plain chat, as the product would
    recs["agent_product"] = {k: (r if r.get("agent_state") == "answered" or k not in recs["plain"] else recs["plain"][k])
                             for k, r in recs["agent"].items()}
    out = {"split": a.split, "primary_scope": bool(a.primary), "arms": {}, "policies": {}, "near_zero": []}
    for arm, rs in recs.items():
        have = [i for i in items if i["id"] in rs]
        if not have: continue
        oc, noline, sec, cpu, peak, rpeak, tok = [], 0, [], [], [], [], [0, 0]
        for i in have:
            r = rs[i["id"]]
            if r.get("not_applicable"): r = recs["plain"].get(i["id"]) or r
            g = regrade(i, oracles[i["id"]], r); oc.append(g["outcome"])
            noline += i["answer_type"] != "code" and score.answer_line(r["reply"]) is None
            sec.append(r.get("seconds", 0)); cpu.append(r.get("adapter_cpu_s", 0) or 0)
            peak.append(r.get("adapter_peak_rss_mb") or 0); rpeak.append(r.get("runner_peak_rss_mb") or 0)
            u = r.get("usage") or {}; tok[0] += int(u.get("prompt_tokens", 0) or 0); tok[1] += int(u.get("completion_tokens", 0) or 0)
        s = summarize(oc)
        s.update(sem_linha=noline, latency_p50=pct(sec, .5), latency_p90=pct(sec, .9), cpu_s_mean=round(statistics.mean(cpu), 1),
                 adapter_peak_rss_mb=max(peak), runner_peak_rss_mb=max(rpeak), prompt_tokens=tok[0], completion_tokens=tok[1],
                 by_domain={d: summarize([o for o, i in zip(oc, have) if i["domain"] == d]) for d in sorted({i["domain"] for i in have})})
        if arm.startswith("engine"):
            s["decisions"] = {}
            for i in have:
                d = rs[i["id"]].get("decision", "not_applicable" if rs[i["id"]].get("not_applicable") else "?")
                s["decisions"][d] = s["decisions"].get(d, 0) + 1
            s["repaired"] = sum(1 for i in have if rs[i["id"]].get("repaired"))
            s["failed_checks"] = {}
            for i in have:
                for k, v in (rs[i["id"]].get("checks") or {}).items():
                    if v: s["failed_checks"][k] = s["failed_checks"].get(k, 0) + 1
        out["arms"][arm] = s
    eng = recs.get(a.engine_arm) or {}
    common = [i for i in items if i["id"] in recs["plain"] and i["id"] in eng]
    for p in POLICIES:
        oc = [score.grade(i, oracles[i["id"]], policies(i, oracles[i["id"]], recs["plain"][i["id"]], eng[i["id"]])[p])["outcome"]
              if i["answer_type"] != "code" else regrade(i, oracles[i["id"]], recs["plain"][i["id"]])["outcome"] for i in common]
        out["policies"][p] = summarize(oc)
    if common:   # B8: a policy over plain + engine records costs both
        sec = [recs["plain"][i["id"]].get("seconds", 0) + (0 if eng[i["id"]].get("not_applicable") else eng[i["id"]].get("seconds", 0)) for i in common]
        cpu = [(recs["plain"][i["id"]].get("adapter_cpu_s") or 0) + (eng[i["id"]].get("adapter_cpu_s") or 0) for i in common]
        tok = sum(int((recs["plain"][i["id"]].get("usage") or {}).get("completion_tokens", 0) or 0) + int((eng[i["id"]].get("usage") or {}).get("completion_tokens", 0) or 0) for i in common)
        out["policy_cost"] = {"latency_p50": pct(sec, .5), "latency_p90": pct(sec, .9), "cpu_s_mean": round(statistics.mean(cpu), 1), "completion_tokens": tok}
    # primary test (PROTOCOL A5/A6): chosen policy vs plain, wrong vs not-wrong, one-sided exact McNemar
    if common:
        pw = [regrade(i, oracles[i["id"]], recs["plain"][i["id"]])["outcome"] for i in common]
        ew = [score.grade(i, oracles[i["id"]], policies(i, oracles[i["id"]], recs["plain"][i["id"]], eng[i["id"]])[a.policy])["outcome"]
              if i["answer_type"] != "code" else regrade(i, oracles[i["id"]], recs["plain"][i["id"]])["outcome"] for i in common]
        b = sum(p == "wrong" and e != "wrong" for p, e in zip(pw, ew)); c = sum(p != "wrong" and e == "wrong" for p, e in zip(pw, ew))
        lost = sum(p == "correct" and e != "correct" for p, e in zip(pw, ew)); n = len(common); margin = math.ceil(0.05 * n)
        pval = binom_one_sided(b, b + c)
        verdict = "inconclusive" if b + c < 6 else ("accepted" if pval < 0.05 and lost <= margin else "rejected")
        out["primary"] = {"policy": a.policy, "engine_arm": a.engine_arm, "n": n, "plain_wrong_engine_not": b, "engine_wrong_plain_not": c,
                          "p_one_sided": round(pval, 4), "correct_lost_paired": lost, "margin": margin, "verdict": verdict}
    for i in items:
        o = oracles.get(i["id"])
        if isinstance(o, dict) and "float" in o and abs(o["float"]) < 1: out["near_zero"].append(i["id"])
    txt = json.dumps(out, ensure_ascii=False, indent=1)
    if a.json: Path(a.json).write_text(txt, encoding="utf-8")
    print(txt)


if __name__ == "__main__":
    main()
