"""Bounded tool-using agent (mission priority 16). PREPARED, NOT VERIFIED: no route, not wired into conversations, never chosen
by Auto. A real-model evaluation (fixed task set with deterministic oracles, paired McNemar p < 0.05 against the plain model)
must come first.

Loop: the model answers with ONE JSON object per turn, either {"tool": NAME, "args": {...}} or {"answer": "..."}. The agent
checks the tool is on the allow-list AND that the caller's key may use it (same rules as the direct routes, authz.Policy), runs
it through the injected tool_call, and feeds the real result (or the real error) back. Nothing is ever invented: every exit
is a named state.

Tools (read-only, deterministic): exact.eval (exactmath, in-process), science.eval, construction.calc (minus the DTU engines),
table.analyze (only on a file the caller owns, fetched through the injected files_get(owner, file_id)).
Excluded on purpose, each with a test: research.search (search.web is disabled by decision), code.run (not verified; owner
decision C4), memory and any write, any network access, and any worker op not listed here (no dispatch by name).

States: answered | fallback (the model never produced valid JSON after one repair) | budget_exhausted (steps, tokens or wall
clock) | repeated_call | tool_failed (two tool failures in a row) | denied (the key may not use any tool).
"""
import asyncio, base64, hashlib, json, re, time

import exactmath
from errors import ApiError

MAX_STEPS, MAX_TOKENS, WALL_S, TOOL_S = 6, 6000, 120.0, 30.0
MAX_ARGS_JSON = 4096
DENIED_ENGINES = ("dtu",)                     # ConstruPilot DTU-based engines are not used (standing decision)
EXCLUDED = {"research.search", "code.run", "memory", "file.read", "pdf.read", "pdf.search", "ocr.read", "vision.observe",
            "plans.inspect", "audio.transcribe", "status"}

# tool -> (authz step or None, scope when step is None, description shown to the model)
TOOLS = {
    "exact.eval": (None, "chat", 'cálculo exato: {"program": "..."}. O programa usa só números, nomes de variáveis, + - * / // % ** e '
                                 'parênteses, e as funções round, min, max, abs, floor, ceil; uma atribuição por linha, com nomes '
                                 'descritivos; o resultado final na variável answer. O resultado é o valor de answer: confirma que '
                                 'responde exatamente ao que foi perguntado antes de dar a resposta.'),
    "science.eval": ("science", None, 'interpolação/erro: {"nodes": [...], "values": [...], "point": x}'),
    "construction.calc": ("calc", None, 'motor de construção: {"engine": "nome", "params": {...}}'),
    "table.analyze": ("table", None, 'tabela do utilizador: {"file_id": "...", "operation": "sum|mean|count|...", "column": "..."}'),
}


class Budget:
    def __init__(self, steps=MAX_STEPS, tokens=MAX_TOKENS, wall=WALL_S):
        self.steps, self.tokens, self.deadline = steps, tokens, time.monotonic() + wall

    def left(self): return self.deadline - time.monotonic()


def allowed_tools(policy):
    out = []
    for name, (step, scope, _) in TOOLS.items():
        try:
            policy.require_step(step) if step else policy.require_scope(scope)
            out.append(name)
        except ApiError: pass
    return out


def system_prompt(tools):
    lines = ["Respondes em português de Portugal. Podes usar ferramentas. Em cada turno responde com UM objeto JSON e nada mais:",
             '{"tool": "<nome>", "args": {...}} para usar uma ferramenta, ou {"answer": "<resposta final>"}.',
             "Nunca inventes resultados de ferramentas: usa só o que receberes. Ferramentas disponíveis:"]
    lines += ["- %s: %s" % (t, TOOLS[t][2]) for t in tools]
    return "\n".join(lines)


_BARE_ANSWER = re.compile(r'\{\s*"answer"\s*:\s*(-?\d+(?:\.\d+)?/\d+)\s*\}|(-?\d+(?:[.,]\d+)?)')
_FENCE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.S)


def parse_action(text):
    """Strict: exactly one JSON object with either 'answer' (str or number, returned as str) or 'tool' (str) + 'args' (object). Returns dict or None."""
    t = (text or "").strip()
    t = re.sub(r"^<think>\s*</think>\s*", "", t)
    m = _FENCE.match(t)
    if m: t = m.group(1)
    m = _BARE_ANSWER.fullmatch(t)                             # {"answer": 51/25} (invalid JSON, seen on calib) or a bare number
    if m: return {"answer": m.group(1) or m.group(2)}
    try: obj, end = json.JSONDecoder().raw_decode(t)
    except (ValueError, TypeError): return None
    if t[end:].strip().strip("}").strip(): return None        # one object; only stray closing braces may follow (seen on calib)
    if not isinstance(obj, dict): return None
    if set(obj) == {"answer"} and isinstance(obj["answer"], (int, float)) and not isinstance(obj["answer"], bool):
        return {"answer": str(obj["answer"])}                  # a bare number is an answer too (seen on calib, agent-v1.1)
    if set(obj) == {"answer"} and isinstance(obj["answer"], str) and obj["answer"].strip(): return obj
    if set(obj) == {"tool", "args"} and isinstance(obj["tool"], str) and isinstance(obj["args"], dict): return obj
    return None


def digest(tool, args): return hashlib.sha256(json.dumps([tool, args], sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def _check_args(tool, args):
    if len(json.dumps(args, ensure_ascii=False)) > MAX_ARGS_JSON: raise ValueError("argumentos demasiado grandes")
    if tool == "exact.eval":
        if not isinstance(args.get("program"), str): raise ValueError("falta 'program'")
    elif tool == "construction.calc":
        eng = args.get("engine")
        if not isinstance(eng, str) or not re.fullmatch(r"[a-z0-9_]{1,64}", eng): raise ValueError("motor inválido")
        if any(d in eng for d in DENIED_ENGINES): raise ValueError("motor não disponível para o agente")
        if not isinstance(args.get("params", {}), dict): raise ValueError("'params' tem de ser um objeto")
    elif tool == "table.analyze":
        if not isinstance(args.get("file_id"), str) or not isinstance(args.get("operation"), str): raise ValueError("faltam 'file_id' e 'operation'")


async def _run_tool(tool, args, owner, tool_call, files_get):
    if tool == "exact.eval":
        value, _ = exactmath.evaluate(args["program"].replace("\\n", "\n"))   # a literal backslash-n is a line break (no backslash is valid)
        return {"value": exactmath.to_text(value), "exact": "%d/%d" % (value.numerator, value.denominator)}
    if tool == "table.analyze":
        raw = await files_get(owner, args["file_id"])
        if raw is None: raise LookupError("ficheiro não encontrado")       # same answer for absent and not-owned
        params = {k: v for k, v in args.items() if k in ("operation", "column", "filter_column", "equals")}
        params["data"] = base64.b64encode(raw).decode()
        return await tool_call("table.analyze", params)
    if tool == "construction.calc": return await tool_call("construction.calc", {"engine": args["engine"], "params": args.get("params", {})})
    return await tool_call(tool, args)                                    # science.eval


async def run(question, *, policy, owner, model_call, tool_call, files_get, budget=None):
    """model_call(messages, max_tokens) -> (text, usage{total_tokens}); tool_call(op, params) -> dict (raises on failure);
    files_get(owner, file_id) -> bytes | None. Returns {state, answer, trace, usage, parse_failures}."""
    b = budget or Budget()
    tools = allowed_tools(policy)
    out = {"state": None, "answer": None, "trace": [], "usage": {"total_tokens": 0}, "parse_failures": 0, "tools_offered": tools}
    if not tools:
        out["state"] = "denied"; return out
    msgs = [{"role": "system", "content": system_prompt(tools)}, {"role": "user", "content": question}]
    seen, fails, repaired = set(), 0, False
    while True:
        if b.steps <= 0 or b.tokens <= 0 or b.left() <= 0:
            out["state"] = "budget_exhausted"; return out
        try: text, usage = await asyncio.wait_for(model_call(msgs, min(800, b.tokens)), timeout=max(0.1, b.left()))
        except asyncio.TimeoutError:
            out["state"] = "budget_exhausted"; return out
        n = int((usage or {}).get("total_tokens", 0)); out["usage"]["total_tokens"] += n; b.tokens -= n; b.steps -= 1
        act = parse_action(text)
        if act is None:
            out["parse_failures"] += 1
            if repaired:
                out["state"] = "fallback"; return out
            repaired = True
            msgs += [{"role": "assistant", "content": text[:2000]},
                     {"role": "user", "content": "Formato inválido. Responde só com UM objeto JSON: {\"tool\": ..., \"args\": {...}} ou {\"answer\": ...}."}]
            continue
        if "answer" in act:
            out["state"] = "answered"; out["answer"] = act["answer"]; return out
        tool, args = act["tool"], act["args"]; d = digest(tool, args); t0 = time.monotonic()
        step = {"step": len(out["trace"]) + 1, "tool": tool, "args_sha256_16": d}
        if d in seen:
            step["status"] = "repeated"; out["trace"].append(step); out["state"] = "repeated_call"; return out
        seen.add(d)
        try:
            if tool in EXCLUDED or tool not in TOOLS: raise PermissionError("ferramenta não disponível")
            if tool not in tools: raise PermissionError("a chave não autoriza esta ferramenta")
            _check_args(tool, args)
            res = await asyncio.wait_for(_run_tool(tool, args, owner, tool_call, files_get), timeout=min(TOOL_S, max(0.1, b.left())))
            step["status"] = "ok"; fails = 0
            obs = json.dumps({"tool": tool, "result": res}, ensure_ascii=False, default=str)[:4000]
        except asyncio.TimeoutError:
            step["status"] = "timeout"; fails += 1; obs = json.dumps({"tool": tool, "error": "tempo esgotado"}, ensure_ascii=False)
        except Exception as e:
            step["status"] = "denied" if isinstance(e, PermissionError) else "error"; fails += 1
            obs = json.dumps({"tool": tool, "error": str(e)[:300]}, ensure_ascii=False)
        step["seconds"] = round(time.monotonic() - t0, 3); out["trace"].append(step)
        if fails >= 2:
            out["state"] = "tool_failed"; return out
        msgs += [{"role": "assistant", "content": json.dumps(act, ensure_ascii=False)}, {"role": "user", "content": "Resultado: " + obs}]


def render(result):
    """Final text shown to the user: the answer plus the tools actually used (only for state 'answered')."""
    used = [s["tool"] for s in result["trace"] if s.get("status") == "ok"]
    tail = ("\n\n_Ferramentas usadas: %s._" % ", ".join(dict.fromkeys(used))) if used else ""
    return (result["answer"] or "") + tail
