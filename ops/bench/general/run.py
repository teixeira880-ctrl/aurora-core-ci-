"""Collect and grade the general benchmarks against one or more arms (OpenAI-compatible /v1/chat/completions endpoints).

An arm is NAME=URL|MODEL[|KEYFILE]. Examples:
  direct-fast=http://127.0.0.1:11434|granite3.3:2b             (model runtime directly: model effect only)
  gw-fast=http://127.0.0.1:8001|aurora-fast|/path/key.txt       (through the Aurora gateway: what the product serves)
Results: one JSON line per (arm, suite, item) appended to --out/<arm>.jsonl, so an interrupted run resumes where it stopped.
Raw model outputs are kept; grading is recomputed by report.py from them, so the grader can be audited independently.
A transport error (runtime down, timeout) is NOT recorded as an answer: it goes to <arm>.errors.jsonl, the item is retried on
the next resume, and the run stops after MAX_CONSECUTIVE_ERRORS in a row instead of zeroing the rest of an unattended run.

Usage: run.py --data DIR --sample sample_n20.json --arm ... [--suites gsm8k,mmlu,...] --out DIR [--label TEXT]
"""
import argparse, json, platform, sys, time, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent))
import protocol as P
import sandbox


def chat(url, model, key, content, max_tokens, timeout=900):
    body = {"model": model, "messages": [{"role": "user", "content": content}], "max_tokens": max_tokens, "stream": False, **P.GEN}
    h = {"Content-Type": "application/json"}
    if key: h["Authorization"] = "Bearer " + key
    req = urllib.request.Request(url.rstrip("/") + "/v1/chat/completions", data=json.dumps(body).encode(), headers=h)
    t0 = time.monotonic()
    with urllib.request.urlopen(req, timeout=timeout) as r: j = json.loads(r.read())
    return j["choices"][0]["message"]["content"] or "", j.get("usage") or {}, round(time.monotonic() - t0, 2), j["choices"][0].get("finish_reason")


MAX_CONSECUTIVE_ERRORS = 5


def load(data, suite):
    with open(Path(data) / (suite + ".jsonl"), encoding="utf-8") as f: return {it["id"]: it for it in map(json.loads, f)}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--data", required=True); ap.add_argument("--sample", required=True)
    ap.add_argument("--arm", action="append", required=True); ap.add_argument("--suites", default="mmlu,arc_challenge,gsm8k,mbpp,humaneval")
    ap.add_argument("--out", required=True); ap.add_argument("--label", default="")
    a = ap.parse_args(); out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    sample = json.loads(Path(a.sample).read_text())
    if not sandbox.available(): sys.exit("grader sandbox unavailable: code suites cannot be graded safely")
    for spec in a.arm:
        name, rest = spec.split("=", 1); parts = rest.split("|"); url, model = parts[0], parts[1]
        key = Path(parts[2]).read_text().strip() if len(parts) > 2 else None
        f = out / (name + ".jsonl"); done = set(); streak = 0
        if f.exists(): done = {(r["suite"], r["id"]) for r in map(json.loads, f.read_text().splitlines())}
        meta = out / (name + ".meta.json")
        if not meta.exists():
            meta.write_text(json.dumps({"arm": name, "url": url, "model": model, "protocol": P.PROTOCOL, "gen": P.GEN, "max_tokens": P.MAX_TOKENS,
                                        "sample_seed": sample["seed"], "label": a.label, "host": platform.platform(), "python": sys.version.split()[0],
                                        "started": time.strftime("%Y-%m-%dT%H:%M:%S")}, indent=1))
        for suite in a.suites.split(","):
            base = P.DATA_OF.get(suite, suite); items = load(a.data, base)
            for iid in sample["suites"][base]:
                if (suite, iid) in done: continue
                it = items[iid]
                try:
                    text, usage, secs, finish = chat(url, model, key, P.prompt(suite, it), P.MAX_TOKENS[suite]); streak = 0
                except Exception as e:                      # not an answer: logged, retried on resume
                    streak += 1
                    with open(out / (name + ".errors.jsonl"), "a", encoding="utf-8") as fh:
                        fh.write(json.dumps({"suite": suite, "id": iid, "error": "%s: %s" % (type(e).__name__, str(e)[:200]), "t": time.time()}) + "\n")
                    print("%s %-13s %-16s ERROR %s" % (name, suite, iid, type(e).__name__), flush=True)
                    if streak >= MAX_CONSECUTIVE_ERRORS: sys.exit("%d consecutive transport errors: stopping; rerun to resume" % streak)
                    continue
                g = P.grade(suite, it, text, sandbox.run)
                rec = {"arm": name, "suite": suite, "id": iid, "output": text, "usage": usage, "seconds": secs, "finish": finish,
                       "error": None, "protocol": P.PROTOCOL, **g}
                with open(f, "a", encoding="utf-8") as fh: fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                print("%s %-13s %-16s %s %s" % (name, suite, iid, "OK " if g["correct"] else "BAD", secs), flush=True)


if __name__ == "__main__":
    main()
