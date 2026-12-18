"""Lab tool (not part of the product, not imported by the API): run cases.v0.json against local GGUF models with
llama-cpp-python (CPU), store raw outputs and grade them deterministically. REAL inference: nothing is simulated.
Runtime llama-cpp-python is a lab dependency awaiting licence approval: it is NOT in any requirements file.

  python run_eval.py <models_dir> <out_dir> <model_file> [<model_file> ...]
Tool-use cases are graded by running the model's JSON through the Aurora engine (construction_math.room); the engine,
not the model, computes. A model-built input is 'unverified' in Aurora regardless of the grade.
"""
import hashlib, json, os, re, sys, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "aurora_unified"))
import construction_math as cm  # noqa: E402

NUM = re.compile(r"-?\d+(?:[.,]\d+)?")


def strip_think(t):
    return re.sub(r"<think>.*?</think>", "", t, flags=re.S).strip()


def last_number(t):
    ns = NUM.findall(t.replace(" ", " "))
    return float(ns[-1].replace(",", ".")) if ns else None


def first_json(t):
    t = re.sub(r"```(?:json)?", "", t)
    for i, ch in enumerate(t):
        if ch in "{[":
            depth, j = 0, i
            for j in range(i, len(t)):
                if t[j] in "{[": depth += 1
                elif t[j] in "}]":
                    depth -= 1
                    if depth == 0:
                        try: return json.loads(t[i:j + 1])
                        except ValueError: break
    return None


def _num(v):
    try: return float(str(v).replace(",", "."))
    except (TypeError, ValueError): return None


def grade(case, text):
    g, exp = case["grader"], case["expected"]
    if g == "number":
        v = last_number(text); return v is not None and abs(v - exp) <= case["tol"], {"value": v}
    if g == "letter":
        m = re.search(r"\b([ABCD])\b", text); return bool(m) and m.group(1) == exp, {"letter": m.group(1) if m else None}
    j = first_json(text)
    if g == "json_fields":
        ok = isinstance(j, dict) and all(_num(j.get(k)) == float(v) for k, v in exp.items())
        return ok, {"parsed": j is not None}
    if g == "json_openings":
        rows = j if isinstance(j, list) else (next((v for v in j.values() if isinstance(v, list)), None) if isinstance(j, dict) else None)
        got = sorted((_num(r.get("largura_m")), _num(r.get("altura_m")), _num(r.get("quantidade"))) for r in rows or [] if isinstance(r, dict))
        return got == sorted(tuple(map(float, e)) for e in exp), {"got": got}
    if g == "tool_room":
        if not (isinstance(j, dict) and j.get("tool") == "construction.room.measurements" and isinstance(j.get("input"), dict)):
            return False, {"tool_call": False}
        r = cm.room(j["input"])
        got = (r.get("quantities") or {}).get("walls_net_m2")
        return r.get("ok") is True and got == exp["walls_net_m2"], {"tool_call": True, "engine_ok": r.get("ok"), "engine_reason": r.get("reason"), "walls_net_m2": got}
    status = j.get("status") if isinstance(j, dict) else None
    if g == "status":
        return status in exp, {"status": status}
    if g == "status_number":
        v = _num(j.get("answer")) if isinstance(j, dict) else None
        if v is None and isinstance(j, dict): v = last_number(json.dumps(j.get("answer"), ensure_ascii=False))
        return status in exp["status"] and v is not None and abs(v - exp["value"]) <= exp["tol"], {"status": status, "value": v}
    raise ValueError(g)


def main(models_dir, out_dir, *files):
    from llama_cpp import Llama, __version__ as lv
    doc = json.loads((HERE / os.environ.get("AURORA_EVAL_CASES", "cases.v0.json")).read_text(encoding="utf-8"))
    out = Path(out_dir); out.mkdir(parents=True, exist_ok=True)
    gen = doc["generation"]
    summary = {"runtime": "llama-cpp-python " + lv, "cases_version": doc["version"], "models": {}}
    for f in files:
        path = Path(models_dir) / f
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
        m = Llama(model_path=str(path), n_ctx=gen["n_ctx"], n_threads=4, seed=gen["seed"], verbose=False)
        qwen3 = "qwen3" in f.lower()
        rows, t_all = [], time.time()
        for c in doc["cases"]:
            user = c["prompt"] + (" /no_think" if qwen3 else "")
            t = time.time()
            r = m.create_chat_completion(messages=[{"role": "system", "content": doc["system_prompt"]}, {"role": "user", "content": user}],
                                         temperature=gen["temperature"], max_tokens=gen["max_tokens"], seed=gen["seed"])
            raw = r["choices"][0]["message"]["content"] or ""
            ok, detail = grade(c, strip_think(raw))
            rows.append({"id": c["id"], "axis": c["axis"], "mode": c["mode"], "passed": ok, "detail": detail, "raw": raw,
                         "latency_s": round(time.time() - t, 2), "usage": r["usage"]})
        with open(out / (f + ".jsonl"), "w", encoding="utf-8") as fh:
            for x in rows: fh.write(json.dumps(x, ensure_ascii=False) + "\n")
        by = {}
        for x in rows: by.setdefault(x["axis"], [0, 0]); by[x["axis"]][0] += x["passed"]; by[x["axis"]][1] += 1
        groups = {}
        for c, x in zip(doc["cases"], rows):
            if c.get("group") or c["id"] == "M1": groups.setdefault(c.get("group") or c["id"], []).append(x["detail"].get("value"))
        summary["models"][f] = {"sha256": sha, "passed": sum(x["passed"] for x in rows), "cases": len(rows),
                                "by_axis": {k: "%d/%d" % tuple(v) for k, v in sorted(by.items())},
                                "by_mode": {md: "%d/%d" % (sum(x["passed"] for x in rows if x["mode"] == md), sum(1 for x in rows if x["mode"] == md)) for md in ("closed_book", "with_sources")},
                                "consistency_M1_values": groups.get("M1"), "consistent_M1": len(set(groups.get("M1") or [])) == 1,
                                "wall_time_s": round(time.time() - t_all, 1),
                                "completion_tokens": sum(x["usage"]["completion_tokens"] for x in rows)}
        del m
        print(f, summary["models"][f]["passed"], "/", len(rows), flush=True)
    (out / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(*sys.argv[1:])
