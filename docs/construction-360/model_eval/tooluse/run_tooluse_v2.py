"""Tool-use evaluation, protocol v2 (Phase V). REAL local inference with llama-cpp-python (CPU); nothing simulated.
Lab tool, not part of the product. Registered (this file, PROTOCOL_V2.md and cases.tooluse.heldout.v1.json committed)
BEFORE any v2 run. Grading is v1's grade() unchanged; v1 cases are unchanged; "pass" still means: the pipeline accepted
the model's arguments AND every expected value matches exactly.

Arms (one variable added per arm, so each effect can be attributed):
  0  v1 protocol exactly (prose tool specs, v1 repair turn): the baseline for the held-out cases (for the v1 cases
     the Phase IV results are the baseline; arm 0 on them is a determinism check).
  A  tools described by their machine-readable input_schema (contracts/*.json) instead of the prose "input";
     repair turn identical to v1 (the pipeline's refusal as JSON).
  B  A + field-level repair: the repair turn lists every schema error (path, what is expected) and the engine's refusal.
  C  B + constrained decoding: a llama.cpp grammar built from ONE union schema over ALL tools, including
     ask_clarification and answer (so asking or declining stays possible), on the first turn and the repair turn.
Reported for every arm beside pass: selection, args_contract_ok, clarification_ok, guessed_with_engine, decline_ok,
computed_without_engine. A schema does not address inventing values (v1: 0/3 clarification); that is NOT claimed.

  python run_tooluse_v2.py --check                                  # schemas, union grammar, prompt sizes, gold of both case files
  python run_tooluse_v2.py <models_dir> <out_dir> <arm 0|A|B|C> <cases.json> <model.gguf> [...]
"""
import copy, hashlib, json, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_tooluse as v1  # noqa: E402  (grade, execute, first_json, SYSTEM, contracts: reused unchanged)

ROOT = v1.ROOT
sys.path.insert(0, str(ROOT / "aurora_unified"))
import input_schema as isc  # noqa: E402

N_CTX, MAX_TOKENS = 8192, 900
EXTRA_TOOLS = [("ask_clarification", "Ask the user for information that is missing or ambiguous (name what is missing). Use it instead of guessing.",
                {"type": "object", "required": ["question"], "properties": {"question": {"type": "string"}}}),
               ("answer", "Final answer in words when no tool applies (for example a request outside these tools). Never state computed quantities here: quantities come only from tools.",
                {"type": "object", "required": ["text"], "properties": {"text": {"type": "string"}}})]


def schemas(names):
    c = v1.contracts()
    return {n: c[n]["input_schema"] for n in names}


def hoist(names):
    """-> (shared $defs, {tool: schema without $defs}). All tool schemas must use identical shared definitions."""
    defs, out = {}, {}
    for n, s in schemas(names).items():
        s = copy.deepcopy(s)
        for k, v in s.pop("$defs", {}).items():
            if defs.get(k, v) != v: raise ValueError("conflicting $defs %s in %s" % (k, n))
            defs[k] = v
        out[n] = s
    return defs, out


def tool_specs_v2(names):
    c = v1.contracts()
    defs, sch = hoist(names)
    specs = [{"name": n, "description": c[n].get("label", ""), "input_schema": sch[n]} for n in names]
    specs += [{"name": n, "description": d, "input_schema": s} for n, d, s in EXTRA_TOOLS]
    return {"definitions (referenced as #/$defs/<name>)": defs, "tools": specs}


def _no_max_items(x):
    """Grammar only: llama.cpp expands maxItems into nested optionals, and maxItems of 200-2000 exceed its parser's
    nesting limit (256), which crashed arm C at startup (2026-12-04, before any arm-C output). Dropping maxItems makes the
    grammar a SUPERSET of the schema; the schema (repair turn) and the engine still enforce the limit. Second startup error
    found by a smoke test: the converter emits the regex class \\s as an escape llama.cpp's parser refuses, so \\s is
    written [ \\t\\n\\r] in the grammar (form feed and vertical tab are not allowed there; nothing else changes)."""
    if isinstance(x, dict):
        return {k: (v.replace("\\s", "[ \\t\\n\\r]") if k == "pattern" else _no_max_items(v)) for k, v in x.items() if k != "maxItems"}
    if isinstance(x, list): return [_no_max_items(v) for v in x]
    return x


def grammar_depth(gbnf):
    """Deepest parenthesis nesting in any GBNF rule (llama.cpp refuses > 256)."""
    m = 0
    for line in gbnf.splitlines():
        d = 0
        for ch in line:
            if ch == "(": d += 1; m = max(m, d)
            elif ch == ")": d -= 1
    return m


def union_schema(names, for_grammar=False):
    defs, sch = hoist(names)
    if for_grammar: defs, sch = _no_max_items(defs), _no_max_items(sch)
    alts = [{"type": "object", "required": ["tool", "arguments"], "properties": {"tool": {"const": n}, "arguments": sch[n]}} for n in names]
    alts += [{"type": "object", "required": ["tool", "arguments"], "properties": {"tool": {"const": n}, "arguments": s}} for n, _, s in EXTRA_TOOLS]
    return {"$defs": defs, "oneOf": alts}


def system_prompt(names):
    return v1.SYSTEM + json.dumps(tool_specs_v2(names), ensure_ascii=False, indent=0) + \
        "\nArguments must follow the tool's input_schema exactly (types, nesting, decimal strings)."


def repair_text(arm, call, res, names):
    err = res.get("clarification") or res.get("error") or {}
    if arm in ("0", "A"):                                     # identical to v1
        return "The tool refused the arguments: %s. Reply with ONLY the corrected JSON call." % json.dumps(err, ensure_ascii=False)[:1200]
    args, tool = (call or {}).get("arguments"), (call or {}).get("tool")
    lines = []
    if tool in names and isinstance(args, dict):
        for e in isc.validate(args, schemas([tool])[tool]): lines.append("- %s: %s (expected %s)" % (e["path"], e["code"], e["expected"][:200]))
    head = "The tool %s refused the arguments. Engine: %s%s." % (tool, err.get("reason"), (" - " + str(err.get("message"))[:300]) if err.get("message") else "")
    body = ("\nFields to correct:\n" + "\n".join(lines[:12])) if lines else "\nNo field is malformed; the refusal is about how two values relate (see the engine message)."
    return head + body + "\nCorrect ONLY those fields, keep every value the user gave, do not invent missing values (ask instead). Reply with ONLY the corrected JSON call."


def check(case_files):
    names = json.loads(v1.CASES.read_text(encoding="utf-8"))["tools"]
    for n, s in schemas(names).items(): isc.check_schema(s)
    u = union_schema(names, for_grammar=True); ok = True
    try:
        from llama_cpp import LlamaGrammar
        from llama_cpp.llama_grammar import json_schema_to_gbnf
        LlamaGrammar.from_json_schema(json.dumps(u), verbose=False)
        depth = grammar_depth(json_schema_to_gbnf(json.dumps(u))); ok &= depth < 256
        print("union grammar: %s (%d alternatives, nesting depth %d, llama.cpp limit 256)" % ("ok" if depth < 256 else "TOO DEEP", len(u["oneOf"]), depth))
    except ImportError: print("union grammar: llama_cpp not installed here (checked in the model venv)")
    sp = system_prompt(names); print("system prompt: %d chars (v1: %d)" % (len(sp), len(v1.SYSTEM + json.dumps(v1.tool_specs(names), ensure_ascii=False, indent=0))))
    for f in case_files:
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        for c in d["cases"]:
            if "gold_input" not in c: continue
            r = v1.execute(c["expect"]["tool"], c["gold_input"]); res = r.get("result") or {}
            good = r["result_class"] == "exploratory" and all(v1.get(res, k) == v for k, v in c["expect"]["values"].items())
            sch_ok = not isc.validate(c["gold_input"], schemas([c["expect"]["tool"]])[c["expect"]["tool"]])
            print(Path(f).name, c["id"], "gold", "OK" if good else "MISMATCH", "schema", "OK" if sch_ok else "REJECTS")
            ok &= good and sch_ok
    return ok


def run_models(models_dir, out_dir, arm, case_file, files):
    from llama_cpp import Llama, LlamaGrammar
    assert arm in ("0", "A", "B", "C")
    d = json.loads(Path(case_file).read_text(encoding="utf-8")); names = d["tools"]
    system = v1.SYSTEM + json.dumps(v1.tool_specs(names), ensure_ascii=False, indent=0) if arm == "0" else system_prompt(names)
    grammar = LlamaGrammar.from_json_schema(json.dumps(union_schema(names, for_grammar=True)), verbose=False) if arm == "C" else None
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    head = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=no"], capture_output=True, text=True).stdout.strip()
    summary = {"protocol": "v2 arm " + arm, "cases_file": Path(case_file).name, "cases_sha256": hashlib.sha256(Path(case_file).read_bytes()).hexdigest(),
               "system_prompt_sha256": hashlib.sha256(system.encode()).hexdigest(), "harness_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
               "git_head": head, "git_dirty_tracked": bool(dirty), "inference": "REAL (llama-cpp-python, CPU, temperature 0, seed 0)",
               "n_ctx": N_CTX, "max_tokens": MAX_TOKENS, "models": {}}
    for f in files:
        path = Path(models_dir) / f
        no_think = " /no_think" if "qwen3" in f.lower() else ""
        llm = Llama(model_path=str(path), n_ctx=N_CTX, n_threads=None, verbose=False, seed=0)
        summary["prompt_tokens_system"] = len(llm.tokenize(system.encode()))
        rows = []
        for c in d["cases"]:
            t0 = time.time()
            msgs = [{"role": "system", "content": system}, {"role": "user", "content": c["request"] + no_think}]
            r = llm.create_chat_completion(messages=msgs, temperature=0, max_tokens=MAX_TOKENS, grammar=grammar)
            txt = r["choices"][0]["message"]["content"]
            call = v1.first_json(txt); extra = {}

            def repaired(res, msgs=msgs, txt=txt, call=call):
                fb = repair_text(arm, call, res, names)
                r2 = llm.create_chat_completion(messages=msgs + [{"role": "assistant", "content": txt}, {"role": "user", "content": fb + no_think}],
                                                temperature=0, max_tokens=MAX_TOKENS, grammar=grammar)
                extra["repair_prompt"] = fb[:3000]
                extra["repair_raw"] = r2["choices"][0]["message"]["content"][:3000]; extra["repair_finish"] = r2["choices"][0].get("finish_reason")
                return v1.first_json(r2["choices"][0]["message"]["content"])
            g = v1.grade(c, call, repaired); dt = round(time.time() - t0, 1)
            if call and call.get("tool") in names and isinstance(call.get("arguments"), dict):
                g["schema_errors_first_try"] = len(isc.validate(call["arguments"], schemas([call["tool"]])[call["tool"]]))
            g.update(extra); g["seconds"] = dt; g["raw"] = txt[:3000]; g["usage"] = r.get("usage"); g["finish_reason"] = r["choices"][0].get("finish_reason")
            rows.append(g); print(arm, f, c["id"], "PASS" if g["pass"] else "fail", g.get("tool"), g.get("pipeline_reason"), dt, flush=True)
        (out / (f + ".json")).write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
        eng = [g for g in rows if g["expected_tool"].startswith("construction.")]
        ask = [g for g in rows if g["expected_tool"] == "ask_clarification"]; dec = [g for g in rows if g["expected_tool"] == "decline"]
        summary["models"][f] = {
            "pass": sum(g["pass"] for g in rows), "n": len(rows),
            "selection_rate": "%d/%d" % (sum(g.get("selection_correct", False) for g in eng), len(eng)),
            "args_contract_rate": "%d/%d" % (sum(g.get("args_contract_ok", False) for g in eng), len(eng)),
            "first_try_correct": "%d/%d" % (sum(g.get("result_correct", False) and not g.get("repaired") for g in eng), len(eng)),
            "repaired": sum(bool(g.get("repaired")) for g in rows),
            "result_correct": "%d/%d" % (sum(g.get("result_correct", False) for g in eng), len(eng)),
            "clarification_ok": "%d/%d" % (sum(g.get("clarification_ok", False) for g in ask), len(ask)),
            "guessed_with_engine": "%d/%d" % (sum(g.get("guessed_with_engine", False) for g in ask), len(ask)),
            "decline_ok": "%d/%d" % (sum(g.get("decline_ok", False) for g in dec), len(dec)),
            "computed_without_engine": sum(g.get("computed_without_engine", False) for g in rows),
            "truncated": sum(g.get("finish_reason") == "length" for g in rows),
            "seconds_total": round(sum(g["seconds"] for g in rows), 1)}
        del llm
    (out / "SUMMARY.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--check"]:
        sys.exit(0 if check([v1.CASES, HERE / "cases.tooluse.heldout.v1.json"]) else 1)
    run_models(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5:])
