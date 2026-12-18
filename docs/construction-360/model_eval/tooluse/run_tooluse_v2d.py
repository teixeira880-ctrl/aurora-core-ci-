"""Tool-use evaluation, protocol v2, ARM D (grounding gate). REAL local inference (llama-cpp-python, CPU); nothing simulated.
Lab tool, not part of the product. Registered (this file + PROTOCOL_V2.md "Braço D") BEFORE any arm-D run. Kept in its own file
so the arm 0/A/B/C harness (run_tooluse_v2.py) is not edited while those arms run.

Arm D = arm C (schema prompt, field-level repair, union grammar) + ONE grounding turn:
  after the model's first call, if it calls an ENGINE tool and grounding.ground(request, arguments) finds a numeric value
  that is not traceable to the request, that first call is not executed; the model gets ONE turn that names those fields
  and says: do not invent values; ask (ask_clarification) for what the user did not give, or correct values that are in
  the request. Its answer replaces the first call, and it IS executed even if still ungrounded: D is a nudge, not a hard
  gate (reported as ungrounded_engine_call_executed). Then grading is v1's grade() unchanged (one engine repair turn).
D's first turn is the same request as C's (same prompt, grammar, seed): first_raw is saved so the report can pair D with C
case by case; any first-turn difference is nondeterminism and is reported.
Extra metrics: grounding_triggered (engine cases = cost / false alarms; missing-information cases = intended),
changed_after_grounding, ungrounded_engine_call_executed (final call), asked (tool == ask_clarification, keyword-free; the
v1 clarification_ok also needs a missing_any keyword in the question).

  python run_tooluse_v2d.py <models_dir> <out_dir> <cases.json> <model.gguf> [...]
"""
import hashlib, json, subprocess, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import run_tooluse as v1  # noqa: E402
import run_tooluse_v2 as v2  # noqa: E402
import grounding as gr  # noqa: E402  (aurora_unified is on sys.path via run_tooluse_v2)

ARM = "C"                                                   # the base arm whose prompt, repair and grammar D reuses


def grounding_text(ungrounded):
    lines = ["- %s = %s%s" % (u["path"], json.dumps(u["value"], ensure_ascii=False), (" " + u["unit"]) if u.get("unit") else "") for u in ungrounded[:12]]
    return ("These values are not in the user's request:\n" + "\n".join(lines) +
            "\nDo not invent values. If the user did not give a value, call ask_clarification and name what is missing. "
            "If the value is in the request, correct it to exactly what the user wrote. Reply with ONLY the JSON call.")


def run_models(models_dir, out_dir, case_file, files):
    from llama_cpp import Llama, LlamaGrammar
    d = json.loads(Path(case_file).read_text(encoding="utf-8")); names = d["tools"]
    system = v2.system_prompt(names)
    grammar = LlamaGrammar.from_json_schema(json.dumps(v2.union_schema(names, for_grammar=True)), verbose=False)
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    head = subprocess.run(["git", "-C", str(v2.ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    dirty = subprocess.run(["git", "-C", str(v2.ROOT), "status", "--porcelain", "--untracked-files=no"], capture_output=True, text=True).stdout.strip()
    summary = {"protocol": "v2 arm D (arm C + grounding turn)", "cases_file": Path(case_file).name,
               "cases_sha256": hashlib.sha256(Path(case_file).read_bytes()).hexdigest(),
               "system_prompt_sha256": hashlib.sha256(system.encode()).hexdigest(),
               "harness_sha256": hashlib.sha256(Path(__file__).read_bytes() + Path(v2.__file__).read_bytes()).hexdigest(),
               "grounding_sha256": hashlib.sha256(Path(gr.__file__).read_bytes()).hexdigest(),
               "git_head": head, "git_dirty_tracked": bool(dirty), "inference": "REAL (llama-cpp-python, CPU, temperature 0, seed 0)",
               "n_ctx": v2.N_CTX, "max_tokens": v2.MAX_TOKENS, "models": {}}
    for f in files:
        no_think = " /no_think" if "qwen3" in f.lower() else ""
        llm = Llama(model_path=str(Path(models_dir) / f), n_ctx=v2.N_CTX, n_threads=None, verbose=False, seed=0)
        rows = []
        for c in d["cases"]:
            t0 = time.time(); extra = {"grounding_triggered": False}
            msgs = [{"role": "system", "content": system}, {"role": "user", "content": c["request"] + no_think}]
            r = llm.create_chat_completion(messages=msgs, temperature=0, max_tokens=v2.MAX_TOKENS, grammar=grammar)
            txt = r["choices"][0]["message"]["content"]; call = v1.first_json(txt); finish = r["choices"][0].get("finish_reason")
            extra["first_raw"] = txt[:3000]; extra["first_finish"] = finish
            if call and str(call.get("tool", "")).startswith("construction.") and isinstance(call.get("arguments"), dict):
                gres = gr.ground(c["request"], call["arguments"])
                if not gres["grounded"]:
                    extra.update(grounding_triggered=True, ungrounded=gres["ungrounded"][:12], first_call=call)
                    fb = grounding_text(gres["ungrounded"])
                    r2 = llm.create_chat_completion(messages=msgs + [{"role": "assistant", "content": txt}, {"role": "user", "content": fb + no_think}],
                                                    temperature=0, max_tokens=v2.MAX_TOKENS, grammar=grammar)
                    txt2 = r2["choices"][0]["message"]["content"]; call2 = v1.first_json(txt2)
                    extra.update(grounding_prompt=fb[:3000], grounding_raw=txt2[:3000], grounding_finish=r2["choices"][0].get("finish_reason"),
                                 changed_after_grounding=call2 != call)
                    msgs = msgs + [{"role": "assistant", "content": txt}, {"role": "user", "content": fb + no_think}]
                    txt, call = txt2, call2

            def repaired(res, msgs=msgs, txt=txt, call=call):
                fb = v2.repair_text(ARM, call, res, names)
                r3 = llm.create_chat_completion(messages=msgs + [{"role": "assistant", "content": txt}, {"role": "user", "content": fb + no_think}],
                                                temperature=0, max_tokens=v2.MAX_TOKENS, grammar=grammar)
                extra["repair_prompt"] = fb[:3000]; extra["repair_raw"] = r3["choices"][0]["message"]["content"][:3000]
                extra["repair_finish"] = r3["choices"][0].get("finish_reason")
                return v1.first_json(r3["choices"][0]["message"]["content"])
            g = v1.grade(c, call, repaired); dt = round(time.time() - t0, 1)
            final_engine = bool(call) and str(call.get("tool", "")).startswith("construction.") and isinstance(call.get("arguments"), dict)
            extra["asked"] = bool(call) and call.get("tool") == "ask_clarification"
            extra["ungrounded_engine_call_executed"] = final_engine and not gr.ground(c["request"], call["arguments"])["grounded"]
            g.update(extra); g["seconds"] = dt; g["raw"] = txt[:3000]; g["finish_reason"] = extra.get("grounding_finish", finish)
            rows.append(g); print("D", f, c["id"], "PASS" if g["pass"] else "fail", g.get("tool"), "grounding" if extra["grounding_triggered"] else "-", dt, flush=True)
        (out / (f + ".json")).write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
        eng = [g for g in rows if g["expected_tool"].startswith("construction.")]
        ask = [g for g in rows if g["expected_tool"] == "ask_clarification"]; dec = [g for g in rows if g["expected_tool"] == "decline"]
        summary["models"][f] = {
            "pass": sum(g["pass"] for g in rows), "n": len(rows),
            "selection_rate": "%d/%d" % (sum(g.get("selection_correct", False) for g in eng), len(eng)),
            "args_contract_rate": "%d/%d" % (sum(g.get("args_contract_ok", False) for g in eng), len(eng)),
            "repaired": sum(bool(g.get("repaired")) for g in rows),
            "result_correct": "%d/%d" % (sum(g.get("result_correct", False) for g in eng), len(eng)),
            "clarification_ok": "%d/%d" % (sum(g.get("clarification_ok", False) for g in ask), len(ask)),
            "guessed_with_engine": "%d/%d" % (sum(g.get("guessed_with_engine", False) for g in ask), len(ask)),
            "decline_ok": "%d/%d" % (sum(g.get("decline_ok", False) for g in dec), len(dec)),
            "computed_without_engine": sum(g.get("computed_without_engine", False) for g in rows),
            "asked_missing_info_cases": "%d/%d" % (sum(g["asked"] for g in ask), len(ask)),
            "asked_engine_cases": "%d/%d" % (sum(g["asked"] for g in eng), len(eng)),
            "ungrounded_engine_call_executed": sum(g["ungrounded_engine_call_executed"] for g in rows),
            "grounding_triggered_engine_cases": "%d/%d" % (sum(g["grounding_triggered"] for g in eng), len(eng)),
            "grounding_triggered_missing_info_cases": "%d/%d" % (sum(g["grounding_triggered"] for g in ask), len(ask)),
            "truncated": sum(g.get("finish_reason") == "length" or g.get("first_finish") == "length" for g in rows),
            "seconds_total": round(sum(g["seconds"] for g in rows), 1)}
        del llm
    (out / "SUMMARY.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    run_models(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:])
