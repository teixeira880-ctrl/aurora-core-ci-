"""Run the agent-v1 evaluation (PROTOCOL.md): arms 'plain' and 'agent', same model and runtime, one split at a time.

Real model calls go to an OpenAI-compatible /v1/chat/completions endpoint (the dev adapter or the gateway). The agent arm runs
aurora_unified/agent.py with a chat-only policy (tool exact.eval only); no worker is needed. Resumable: one JSON line per
(arm, id) in OUT/<arm>.<split>.jsonl; transport errors are not answers and are retried on resume.

Usage: run_agent_eval.py --url http://127.0.0.1:11434 --model NAME --split calib|heldout --out DIR [--label TEXT]
       run_agent_eval.py --report DIR --split heldout
"""
import argparse, asyncio, json, sys, time, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent / "general")); sys.path.insert(0, str(HERE.parents[2] / "aurora_unified"))
import score
from report import mcnemar_exact, wilson

PROTOCOL, GEN, PLAIN_MAX = "agent-v1.2", {"temperature": 0, "seed": 0}, 1536
AGENT_WALL = 900.0    # CPU dev runtime: one model call takes 30-80 s here; the product default (agent.WALL_S) is for the served runtime


def post(url, model, messages, max_tokens, timeout=900):
    body = {"model": model, "messages": messages, "max_tokens": max_tokens, "stream": False, **GEN}
    req = urllib.request.Request(url.rstrip("/") + "/v1/chat/completions", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r: j = json.loads(r.read())
    return j["choices"][0]["message"]["content"] or "", j.get("usage") or {}


def run_item(arm, url, model, task):
    t0 = time.monotonic()
    if arm == "plain":
        text, usage = post(url, model, [{"role": "user", "content": task["question"]}], PLAIN_MAX)
        rec = {"state": "answered", "reply": text, "usage": usage, "trace": [], "parse_failures": 0,
               "truncated": int(usage.get("completion_tokens", 0)) >= PLAIN_MAX}
    else:
        import agent
        from authz import Policy
        turns = []
        async def model_call(msgs, mt):
            text, usage = await asyncio.to_thread(post, url, model, msgs, mt)
            turns.append({"in_last": str(msgs[-1]["content"])[:1500], "out": text[:4000]}); return text, usage
        async def no_tool(op, params): raise RuntimeError("no worker in this evaluation")
        async def no_files(owner, fid): return None
        r = asyncio.run(agent.run(task["question"], policy=Policy({"scopes": ["chat"]}), owner="eval", model_call=model_call,
                                  tool_call=no_tool, files_get=no_files, budget=agent.Budget(wall=AGENT_WALL)))
        rec = {"state": r["state"], "reply": r["answer"] or "", "usage": r["usage"], "trace": r["trace"], "parse_failures": r["parse_failures"],
               "turns": turns, "budget": {"steps": agent.MAX_STEPS, "tokens": agent.MAX_TOKENS, "wall_s": AGENT_WALL}}
    rec["correct"] = rec["state"] == "answered" and score.correct(rec["reply"], task["answer_float"])
    rec["seconds"] = round(time.monotonic() - t0, 2)
    return rec


def collect(a, tasks):
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    for arm in ("plain", "agent"):
        f = out / ("%s.%s.jsonl" % (arm, a.split))
        done = {json.loads(l)["id"] for l in f.read_text().splitlines()} if f.exists() else set()
        for t in tasks:
            if t["id"] in done: continue
            try: rec = run_item(arm, a.url, a.model, t)
            except Exception as e:
                with open(out / ("%s.%s.errors.jsonl" % (arm, a.split)), "a") as fh: fh.write(json.dumps({"id": t["id"], "error": "%s: %s" % (type(e).__name__, str(e)[:200])}) + "\n")
                print(arm, t["id"], "ERROR", type(e).__name__, flush=True); continue
            rec.update(id=t["id"], arm=arm, protocol=PROTOCOL, model=a.model, label=a.label)
            with open(f, "a", encoding="utf-8") as fh: fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            print(arm, t["id"], "OK " if rec["correct"] else "BAD", rec["state"], rec["seconds"], flush=True)


def report(d, split, tasks):
    want = [t["id"] for t in tasks]; res = {}
    for arm in ("plain", "agent"):
        f = Path(d) / ("%s.%s.jsonl" % (arm, split))
        res[arm] = {r["id"]: r for r in map(json.loads, f.read_text().splitlines())} if f.exists() else {}
        oracle = {t["id"]: t["answer_float"] for t in tasks}
        for r in res[arm].values():   # always re-scored with the current score.py (deterministic on the stored reply)
            r["correct"] = r["state"] == "answered" and score.correct(r["reply"], oracle[r["id"]])
    common = [i for i in want if i in res["plain"] and i in res["agent"]]
    b = sum(1 for i in common if res["agent"][i]["correct"] and not res["plain"][i]["correct"])
    c = sum(1 for i in common if res["plain"][i]["correct"] and not res["agent"][i]["correct"])
    out = {"protocol": PROTOCOL, "split": split, "n_expected": len(want), "n_paired": len(common), "only_agent": b, "only_plain": c,
           "p_mcnemar": round(mcnemar_exact(b, c), 6), "agent_better": b > c and mcnemar_exact(b, c) < 0.05}
    for arm in ("plain", "agent"):
        k = sum(res[arm][i]["correct"] for i in common)
        states = {}
        for i in common: states[res[arm][i]["state"]] = states.get(res[arm][i]["state"], 0) + 1
        out[arm] = {"correct": k, "accuracy": round(k / len(common), 4) if common else None, "wilson95": [round(x, 4) for x in wilson(k, len(common))],
                    "states": states, "truncated": sum(bool(res[arm][i].get("truncated")) for i in common), "parse_failures": sum(res[arm][i]["parse_failures"] for i in common),
                    "median_seconds": sorted(res[arm][i]["seconds"] for i in common)[len(common) // 2] if common else None}
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--url"); ap.add_argument("--model"); ap.add_argument("--split", required=True, choices=["calib", "heldout"])
    ap.add_argument("--out"); ap.add_argument("--label", default=""); ap.add_argument("--report")
    a = ap.parse_args()
    tasks = [t for t in map(json.loads, (HERE / "tasks_v1.jsonl").read_text(encoding="utf-8").splitlines()) if t["split"] == a.split]
    if a.report: print(json.dumps(report(a.report, a.split, tasks), indent=1)); return
    if not (a.url and a.model and a.out): sys.exit("--url, --model and --out are required to collect")
    collect(a, tasks)


if __name__ == "__main__":
    main()
