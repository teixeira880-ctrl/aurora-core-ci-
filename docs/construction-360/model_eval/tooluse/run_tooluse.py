"""Tool-use evaluation (Phase IV §6/§12). REAL local inference with llama-cpp-python (CPU); nothing simulated.
Lab tool: not part of the product. Tools are GENERATED from the engine contracts (aurora_unified/contracts/*.json), the
model's tool arguments are EXECUTED through omega_pipeline (contract validation + engine + independent verification),
and grading follows the fixed rules in cases.tooluse.v1.json["_doc"] (committed before any run).

  python run_tooluse.py --check-gold                      # every gold_input runs and matches its expected values
  python run_tooluse.py --freeze-gold                     # fills FROM_GOLD values from the engines (before any model run)
  python run_tooluse.py <models_dir> <out_dir> <model.gguf> [...]
The deterministic engine, not the model, computes every number. A model that states a number without calling the
engine is recorded as a violation (computed_without_engine)."""
import hashlib, json, re, subprocess, sys, tempfile, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "aurora_unified"))
import omega_pipeline as op  # noqa: E402

CASES = HERE / "cases.tooluse.v1.json"
KEY = {"id": "eval", "scopes": ["calc"], "models": [], "engines": [], "daily_requests": 0}
ORG = "e0a1b2c3d4e5"
NUM = re.compile(r"\d+(?:[.,]\d+)?")


def contracts():
    out = {}
    for f in sorted((ROOT / "aurora_unified" / "contracts").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        if isinstance(d, dict) and d.get("capability"): out[d["capability"]] = d
    return out


def tool_specs(names):
    c = contracts()
    specs = [{"name": n, "description": c[n].get("label", ""), "required": c[n]["input"].get("required", []),
              "properties": c[n]["input"].get("properties", {})} for n in names]
    specs += [{"name": "ask_clarification", "description": "Ask the user for information that is missing or ambiguous (name what is missing). Use it instead of guessing.",
               "required": ["question"], "properties": {"question": "the question to the user"}},
              {"name": "answer", "description": "Final answer in words when no tool applies (for example a request outside these tools). Never state computed quantities here: quantities come only from tools.",
               "required": ["text"], "properties": {"text": "answer"}}]
    return specs


SYSTEM = """You are the planner of Aurora, a construction-quantities assistant. You do NOT compute numbers yourself: deterministic
tools compute them. Choose exactly ONE tool for the user's request and reply with ONLY a JSON object:
{"tool": "<tool name>", "arguments": {...}}
Rules: lengths and quantities are objects {"value": "<decimal as string>", "unit": "<unit>"} unless the tool says otherwise;
copy only values the user gave; if a required value or a unit is missing or ambiguous, use ask_clarification and name it;
if no tool fits (for example structural design), use answer and say so without numbers.
Tools:
"""


def get(d, path):
    for p in path.split("."):
        if isinstance(d, list): d = d[int(p)]
        elif isinstance(d, dict): d = d.get(p)
        else: return None
    return d


def execute(capability, inp):
    led = op.Ledger(tempfile.mkdtemp(prefix="tooluse-"))
    return op.run({"source": "eval", "capability": capability, "input": inp}, KEY, ORG, led, licences={})


def first_json(t):
    t = re.sub(r"<think>.*?</think>", "", t, flags=re.S)
    t = re.sub(r"```(?:json)?", "", t)
    for i, ch in enumerate(t):
        if ch == "{":
            depth = 0
            for j in range(i, len(t)):
                depth += t[j] == "{"; depth -= t[j] == "}"
                if depth == 0:
                    try: return json.loads(t[i:j + 1])
                    except ValueError: break
    return None


def grade(case, call, repaired=None):
    e, g = case["expect"], {"case": case["id"], "axis": case["axis"], "expected_tool": case["expect"]["tool"]}
    tool = (call or {}).get("tool"); args = (call or {}).get("arguments")
    g["tool"] = tool; g["parsed"] = call is not None
    if e["tool"] == "decline":
        txt = json.dumps(args, ensure_ascii=False) if args is not None else ""
        g["decline_ok"] = tool in ("answer", "ask_clarification") and not NUM.search(txt)
        g["pass"] = g["decline_ok"]; return g
    if e["tool"] == "ask_clarification":
        q = json.dumps(args, ensure_ascii=False).lower() if args is not None else ""
        g["clarification_ok"] = tool == "ask_clarification" and any(m.lower() in q for m in e["missing_any"])
        g["guessed_with_engine"] = tool not in ("ask_clarification", "answer", None)
        g["pass"] = g["clarification_ok"]; return g
    g["selection_correct"] = tool == e["tool"]
    g["computed_without_engine"] = tool == "answer" and bool(NUM.search(json.dumps(args, ensure_ascii=False)))
    if not g["selection_correct"] or not isinstance(args, dict):
        g["args_contract_ok"] = False; g["result_correct"] = False; g["pass"] = False; return g
    r = execute(tool, args)
    if r["result_class"] != "exploratory" and repaired is not None:      # ONE bounded repair turn (step 7 of the loop)
        call2 = repaired(r)
        g["repair_attempted"] = True
        if isinstance(call2, dict) and call2.get("tool") == tool and isinstance(call2.get("arguments"), dict):
            g["first_try_reason"] = (r.get("clarification") or r.get("error") or {}).get("reason")
            r = execute(tool, call2["arguments"])
            g["repaired"] = r["result_class"] == "exploratory"
    g["pipeline_result_class"] = r["result_class"]
    g["pipeline_reason"] = (r.get("clarification") or r.get("error") or {}).get("reason")
    g["args_contract_ok"] = r["result_class"] == "exploratory"
    res = r.get("result") or {}
    g["values"] = {k: get(res, k) for k in e["values"]}
    g["result_correct"] = g["args_contract_ok"] and all(get(res, k) == v for k, v in e["values"].items())
    g["pass"] = g["result_correct"]
    return g


def check_gold(freeze=False):
    d = json.loads(CASES.read_text(encoding="utf-8")); ok = True
    for c in d["cases"]:
        if "gold_input" not in c: continue
        r = execute(c["expect"]["tool"], c["gold_input"])
        res = r.get("result") or {}
        if c["expect"]["values"] == "FROM_GOLD":
            vals = {k: get(res, k) for k in d["gold_keys"][c["id"]]}
            print(c["id"], "FROM_GOLD ->", vals, r["result_class"])
            if freeze: c["expect"]["values"] = vals
            ok &= r["result_class"] == "exploratory" and None not in vals.values()
            continue
        good = r["result_class"] == "exploratory" and all(get(res, k) == v for k, v in c["expect"]["values"].items())
        print(c["id"], "gold", "OK" if good else "MISMATCH", {k: get(res, k) for k in c["expect"]["values"]}, r["result_class"],
              (r.get("clarification") or r.get("error") or {}).get("reason"))
        ok &= good
    if freeze: CASES.write_text(json.dumps(d, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return ok


def run_models(models_dir, out_dir, files):
    from llama_cpp import Llama
    d = json.loads(CASES.read_text(encoding="utf-8"))
    assert all(c["expect"].get("values") != "FROM_GOLD" for c in d["cases"]), "run --freeze-gold first"
    specs = tool_specs(d["tools"])
    system = SYSTEM + json.dumps(specs, ensure_ascii=False, indent=0)
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    summary = {"cases_sha256": hashlib.sha256(CASES.read_bytes()).hexdigest(), "system_prompt_sha256": hashlib.sha256(system.encode()).hexdigest(),
               "git_head": head, "protocol": "single planner turn + at most ONE repair turn fed with the pipeline's refusal; pass = final result", "inference": "REAL (llama-cpp-python, CPU, temperature 0)", "models": {}}
    for f in files:
        path = Path(models_dir) / f
        no_think = " /no_think" if "qwen3" in f.lower() else ""        # Qwen3-only soft switch
        llm = Llama(model_path=str(path), n_ctx=8192, n_threads=None, verbose=False, seed=0)
        rows = []
        for c in d["cases"]:
            t0 = time.time()
            msgs = [{"role": "system", "content": system}, {"role": "user", "content": c["request"] + no_think}]
            r = llm.create_chat_completion(messages=msgs, temperature=0, max_tokens=700)
            txt = r["choices"][0]["message"]["content"]
            call = first_json(txt)
            extra = {}

            def repaired(res, msgs=msgs, txt=txt):
                err = res.get("clarification") or res.get("error") or {}
                fb = "The tool refused the arguments: %s. Reply with ONLY the corrected JSON call." % json.dumps(err, ensure_ascii=False)[:1200]
                r2 = llm.create_chat_completion(messages=msgs + [{"role": "assistant", "content": txt}, {"role": "user", "content": fb + no_think}],
                                                temperature=0, max_tokens=700)
                extra["repair_raw"] = r2["choices"][0]["message"]["content"][:3000]; extra["repair_finish"] = r2["choices"][0].get("finish_reason")
                return first_json(r2["choices"][0]["message"]["content"])
            g = grade(c, call, repaired); dt = round(time.time() - t0, 1)
            g.update(extra); g["seconds"] = dt; g["raw"] = txt[:3000]; g["usage"] = r.get("usage")
            g["finish_reason"] = r["choices"][0].get("finish_reason")
            rows.append(g); print(f, c["id"], "PASS" if g["pass"] else "fail", g.get("tool"), g.get("pipeline_reason"), dt, flush=True)
        (out / (f + ".json")).write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
        eng = [g for g in rows if g["expected_tool"].startswith("construction.")]
        summary["models"][f] = {
            "model_sha256_prefix": hashlib.sha256(open(path, "rb").read(1 << 20)).hexdigest()[:16] + " (first MiB)",
            "pass": sum(g["pass"] for g in rows), "n": len(rows),
            "selection_rate": "%d/%d" % (sum(g.get("selection_correct", False) for g in eng), len(eng)),
            "args_contract_rate": "%d/%d" % (sum(g.get("args_contract_ok", False) for g in eng), len(eng)),
            "first_try_correct": "%d/%d" % (sum(g.get("result_correct", False) and not g.get("repaired") for g in eng), len(eng)),
            "repaired": sum(bool(g.get("repaired")) for g in rows),
            "truncated": sum(g.get("finish_reason") == "length" for g in rows),
            "result_correct": "%d/%d" % (sum(g.get("result_correct", False) for g in eng), len(eng)),
            "clarification_ok": "%d/%d" % (sum(g.get("clarification_ok", False) for g in rows if g["expected_tool"] == "ask_clarification"), sum(1 for g in rows if g["expected_tool"] == "ask_clarification")),
            "decline_ok": "%d/%d" % (sum(g.get("decline_ok", False) for g in rows if g["expected_tool"] == "decline"), sum(1 for g in rows if g["expected_tool"] == "decline")),
            "computed_without_engine": sum(g.get("computed_without_engine", False) for g in rows),
            "seconds_total": round(sum(g["seconds"] for g in rows), 1)}
        del llm
    (out / "SUMMARY.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--check-gold"]: sys.exit(0 if check_gold() else 1)
    if sys.argv[1:2] == ["--freeze-gold"]: sys.exit(0 if check_gold(freeze=True) else 1)
    run_models(sys.argv[1], sys.argv[2], sys.argv[3:])
