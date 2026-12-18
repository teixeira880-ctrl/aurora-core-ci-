"""reason-v1 collector (PROTOCOL.md). One JSON line per (arm, item) in OUT/<arm>.<split>.jsonl; resumable; transport errors are
not answers (OUT/<arm>.<split>.errors.jsonl) and are retried on resume.

Arms: plain | agent (agent-v1.2, frozen) | engine | engine_tools (added with the engine). Same model and runtime for all.
Per item it records: reply, usage, wall seconds, the adapter's CPU seconds and RSS (from /proc, --adapter-pid), and the grade.
Usage: run.py --url URL --model NAME --adapter-pid PID --arm ARM --split calib|heldout|public --out DIR [--domains a,b] [--data DIR]
"""
import argparse, asyncio, json, os, sys, time, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent)); sys.path.insert(0, str(HERE.parents[2] / "aurora_unified"))
import score

PROTOCOL, GEN, PLAIN_MAX = "reason-v1", {"temperature": 0, "seed": 0}, 1536
SUFFIX = {"number": "\n\nResolve o problema. Se faltar informação indispensável para responder, diz qual é e responde SEM_DADOS. "
                    "Termina com uma linha exatamente neste formato:\nRESPOSTA: <valor numérico>",
          "choice": "\n\nResolve o problema. Termina com uma linha exatamente neste formato:\nRESPOSTA: <letra da opção>",
          "code": "\n\nEscreve a função completa num único bloco ```python. Termina com a linha:\nRESPOSTA: código"}


def prompt(item): return item["question"].strip() + SUFFIX[item["answer_type"]]


def post(url, model, messages, max_tokens, timeout=900):
    body = {"model": model, "messages": messages, "max_tokens": max_tokens, "stream": False, **GEN}
    req = urllib.request.Request(url.rstrip("/") + "/v1/chat/completions", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r: j = json.loads(r.read())
    return j["choices"][0]["message"]["content"] or "", j.get("usage") or {}


def proc_stats(pid):
    """(cpu seconds, rss MB, peak rss MB) of a process, from /proc; None when unavailable."""
    try:
        f = open("/proc/%d/stat" % pid).read().rsplit(")", 1)[1].split(); tck = os.sysconf("SC_CLK_TCK")
        st = dict(l.split(":", 1) for l in open("/proc/%d/status" % pid) if ":" in l)
        kb = lambda k: int(st[k].split()[0]) / 1024
        return (int(f[11]) + int(f[12])) / tck, round(kb("VmRSS"), 1), round(kb("VmHWM"), 1)
    except (OSError, KeyError, ValueError, IndexError): return None


def run_plain(a, item):
    text, usage = post(a.url, a.model, [{"role": "user", "content": prompt(item)}], PLAIN_MAX)
    return {"reply": text, "usage": usage, "truncated": int(usage.get("completion_tokens", 0)) >= PLAIN_MAX, "calls": 1}


AGENT_SUFFIX = {"number": "\n\nSe faltar informação indispensável para responder, diz qual é e responde SEM_DADOS.", "choice": "", "code": ""}


def agent_prompt(item):
    """PROTOCOL v1.2 B1: the agent gets the SEM_DADOS instruction but NOT the `RESPOSTA:` line demand, which conflicts with its JSON
    protocol (calibration: 21/36 runs ended without an answer). The runner wraps the agent's answer in `RESPOSTA:` itself."""
    return item["question"].strip() + AGENT_SUFFIX[item["answer_type"]]


def run_agent(a, item):
    import agent
    from authz import Policy
    calls = []
    async def model_call(msgs, mt):
        text, usage = await asyncio.to_thread(post, a.url, a.model, msgs, mt); calls.append(text[:4000]); return text, usage
    async def no_tool(op, params): raise RuntimeError("no worker in this evaluation")
    async def no_files(owner, fid): return None
    r = asyncio.run(agent.run(agent_prompt(item), policy=Policy({"scopes": ["chat"]}), owner="eval", model_call=model_call, tool_call=no_tool,
                              files_get=no_files, budget=agent.Budget(wall=900.0)))
    ans = r["answer"] or ""
    reply = ans if score.answer_line(ans) is not None or item["answer_type"] == "code" else ("RESPOSTA: " + ans if ans else "")
    return {"reply": reply, "agent_state": r["state"], "trace": r["trace"], "turns": calls, "usage": r["usage"], "calls": len(calls),
            "parse_failures": r["parse_failures"]}


ARMS = {"plain": run_plain, "agent": run_agent}
QUANT = ("math", "engineering", "finance", "interpretation")


def run_engine(a, item, with_tools=False):
    """Arms 3/4 (stage-2 addition, PROTOCOL v1.1 A1). Quantitative items only; others are recorded as not applicable and
    the report reuses the plain record for them (declared)."""
    if item["answer_type"] != "number":
        return {"reply": "", "not_applicable": True, "calls": 0, "usage": {}}
    from reasoning import engine, tools
    async def model_call(msgs, mt): return await asyncio.to_thread(post, a.url, a.model, msgs, mt)
    return asyncio.run(engine.solve(item["question"], model_call, tools=tools if with_tools else None))


ARMS.update(engine=run_engine, engine_tools=lambda a, item: run_engine(a, item, True))


def _sha(path):
    import hashlib
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def load_items(split, data=None):
    if split in ("public", "probe"):     # probe (v1.2): gsm8k items from the old general sample_calib, never in the primary test
        import make_public
        return make_public.load_public(data, **({"spec": HERE / "probe_v1.json"} if split == "probe" else {}))
    return [json.loads(l) for l in open(HERE / ("%s_v1.jsonl" % split), encoding="utf-8") if l.strip()]


def main():
    ap = argparse.ArgumentParser()
    for k in ("--url", "--model", "--arm", "--split", "--out", "--domains", "--data", "--label", "--adapter-src"): ap.add_argument(k)
    ap.add_argument("--adapter-pid", type=int)
    ap.add_argument("--gguf-sha256", default="")
    ap.add_argument("--allow-frozen-lane", action="store_true")
    a = ap.parse_args()
    items = load_items(a.split, a.data)
    doms = a.domains.split(",") if a.domains else None
    if a.split in ("heldout", "public"):  # PROTOCOL v1.1 §A3 (+ v1.2 for public): logic/code lanes stay unrun until frozen
        doms = doms or list(QUANT)
        if set(doms) - set(QUANT) and not a.allow_frozen_lane: raise SystemExit(a.split + ": lane %s not frozen" % sorted(set(doms) - set(QUANT)))
    if doms: items = [i for i in items if i["domain"] in doms]
    runtime = {"gguf_sha256": a.gguf_sha256, "adapter_sha256": _sha(a.adapter_src) if a.adapter_src else "", **GEN}
    oracles = json.loads((HERE / ("%s_v1_oracles.json" % a.split)).read_text()) if a.split not in ("public", "probe") else None
    if oracles is None:
        import make_oracles
        oracles = {i["id"]: make_oracles.oracle(i) for i in items}
    import sandbox
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True); f = out / ("%s.%s.jsonl" % (a.arm, a.split))
    done = {json.loads(l)["id"] for l in f.read_text().splitlines()} if f.exists() else set()
    for it in items:
        if it["id"] in done: continue
        s0 = proc_stats(a.adapter_pid) if a.adapter_pid else None; t0 = time.monotonic()
        try: rec = ARMS[a.arm](a, it)
        except Exception as e:
            with open(out / ("%s.%s.errors.jsonl" % (a.arm, a.split)), "a") as fh: fh.write(json.dumps({"id": it["id"], "error": "%s: %s" % (type(e).__name__, str(e)[:200])}) + "\n")
            print(a.arm, it["id"], "ERROR", type(e).__name__, flush=True); continue
        import resource
        rec["runner_peak_rss_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
        rec["seconds"] = round(time.monotonic() - t0, 2); s1 = proc_stats(a.adapter_pid) if a.adapter_pid else None
        if s0 and s1: rec.update(adapter_cpu_s=round(s1[0] - s0[0], 2), adapter_rss_mb=s1[1], adapter_peak_rss_mb=s1[2])
        rec["grade"] = score.grade(it, oracles[it["id"]], rec["reply"], sandbox.run)
        rec.update(id=it["id"], domain=it["domain"], arm=a.arm, split=a.split, protocol=PROTOCOL, model=a.model, label=a.label or "", runtime=runtime)
        with open(f, "a", encoding="utf-8") as fh: fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(a.arm, it["id"], rec["grade"]["outcome"], rec["seconds"], flush=True)


if __name__ == "__main__":
    main()
