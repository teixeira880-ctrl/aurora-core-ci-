"""Wire translators: OpenAI Responses / Anthropic Messages <-> the one real core path (chat completions)."""
import json, time, uuid
import config
from errors import ApiError

MODEL_IDS = ("aurora-fast", "aurora-pro")


def _alias_table():
    try: return json.loads(__import__("os").environ.get("AUA_ALIASES", "{}"))
    except ValueError: return {}


def resolve_model(name):
    name = name or "aurora-fast"
    name = _alias_table().get(name, name)       # opt-in only; no default gpt-*/claude-* mapping
    if name not in MODEL_IDS:
        raise ApiError(404, "model_not_found", "Model not found: use aurora-fast or aurora-pro")
    return name


def unsupported(what):
    return ApiError(400, "unsupported_feature", "Unsupported feature: " + what)


def _text_of(content, where):
    if isinstance(content, str): return content
    if isinstance(content, list):
        out = []
        for p in content:
            if isinstance(p, dict) and p.get("type") in ("text", "input_text", "output_text") and isinstance(p.get("text"), str):
                out.append(p["text"])
            else:
                raise unsupported("non-text content in " + where + " (images/files are not supported on this endpoint)")
        return "".join(out)
    if content is None: return ""
    raise ApiError(400, "invalid_request_error", "Invalid content in " + where)


def common_checks(b):
    if b.get("stream"): raise unsupported("stream=true (streaming not available)")
    if b.get("n") not in (None, 1): raise unsupported("n>1")
    for k in ("audio", "modalities", "web_search_options", "logprobs", "prediction"):
        if b.get(k): raise unsupported(k)
    mt = b.get("max_tokens") or b.get("max_completion_tokens") or b.get("max_output_tokens") or config.DEFAULT_MAX_TOKENS
    if not isinstance(mt, int) or mt < 1: raise ApiError(400, "invalid_request_error", "max_tokens must be a positive integer")
    return min(mt, config.MAX_TOKENS_CAP)


def check_tools(tools):
    tools = tools or []
    if len(tools) > config.MAX_TOOLS: raise ApiError(400, "invalid_request_error", "Too many tools")
    out = []
    for t in tools:
        if t.get("type") not in (None, "function"):
            raise unsupported("tool type " + str(t.get("type")) + " (only client-executed function tools)")
        out.append(t)
    return out


def response_format(rf):
    if not rf: return None
    t = rf.get("type")
    if t in ("text", None): return None
    if t == "json_object": return {"type": "json_object"}
    if t == "json_schema":
        js = rf.get("json_schema") or rf
        if js.get("strict"): raise unsupported("strict JSON schema (cannot be validated by this server)")
        return {"type": "json_schema", "json_schema": js}
    raise unsupported("response_format " + str(t))


def size_guard(messages):
    n = sum(len(m.get("content") or "") if isinstance(m.get("content"), str) else 0 for m in messages)
    if n > config.MAX_CONTEXT_CHARS:
        raise ApiError(400, "context_length_exceeded", "Input exceeds the context limit of this server")


# ---------- chat completions ----------
def chat_request(b):
    msgs = b.get("messages")
    if not isinstance(msgs, list) or not msgs or len(msgs) > config.MAX_MESSAGES:
        raise ApiError(400, "invalid_request_error", "messages must be a non-empty list")
    clean = []
    for m in msgs:
        role = m.get("role")
        if role == "developer": role = "system"
        if role not in ("system", "user", "assistant", "tool"):
            raise ApiError(400, "invalid_request_error", "Invalid role")
        e = {"role": role, "content": _text_of(m.get("content"), "message")}
        for k in ("tool_calls", "tool_call_id", "name"):
            if m.get(k) is not None: e[k] = m[k]
        clean.append(e)
    return _core_payload(b, clean)


def _core_payload(b, messages):
    p = {"model": resolve_model(b.get("model")), "messages": messages, "max_tokens": common_checks(b), "stream": False}
    for k in ("temperature", "top_p", "stop", "seed"):
        if b.get(k) is not None: p[k] = b[k]
    tools = check_tools(b.get("tools"))
    if tools:
        p["tools"] = tools
        if b.get("tool_choice") is not None: p["tool_choice"] = b["tool_choice"]
    rf = response_format(b.get("response_format"))
    if rf: p["response_format"] = rf
    size_guard(messages)
    return p


def _choice(core):
    try:
        ch = core["choices"][0]
        return ch["message"], ch.get("finish_reason"), core.get("usage") or {}
    except (KeyError, IndexError, TypeError):
        raise ApiError(502, "bad_gateway", "Unexpected response from core")


def chat_response(core, model, rid):
    msg, fr, u = _choice(core)
    m = {"role": "assistant", "content": msg.get("content")}
    if msg.get("tool_calls"): m["tool_calls"] = msg["tool_calls"]
    return {"id": "chatcmpl-" + rid, "object": "chat.completion", "created": int(time.time()), "model": model,
            "choices": [{"index": 0, "message": m, "finish_reason": fr or "stop"}],
            "usage": {"prompt_tokens": u.get("prompt_tokens", 0), "completion_tokens": u.get("completion_tokens", 0),
                      "total_tokens": u.get("total_tokens", 0)}}


# ---------- Responses ----------
def _fn_tools_resp(tools):
    out = []
    for t in tools or []:
        if t.get("type") not in (None, "function"):
            raise unsupported("tool type " + str(t.get("type")))
        out.append({"type": "function", "function": {"name": t.get("name"), "description": t.get("description", ""),
                                                      "parameters": t.get("parameters") or {"type": "object", "properties": {}}}})
    return out


def responses_request(b):
    msgs = []
    if b.get("instructions"): msgs.append({"role": "system", "content": _text_of(b["instructions"], "instructions")})
    inp = b.get("input")
    if isinstance(inp, str): msgs.append({"role": "user", "content": inp})
    elif isinstance(inp, list):
        for it in inp:
            t = it.get("type", "message")
            if t == "message":
                role = "system" if it.get("role") == "developer" else it.get("role")
                if role not in ("system", "user", "assistant"): raise ApiError(400, "invalid_request_error", "Invalid role")
                msgs.append({"role": role, "content": _text_of(it.get("content"), "input")})
            elif t == "function_call":
                msgs.append({"role": "assistant", "content": "", "tool_calls": [{"id": it.get("call_id"), "type": "function",
                             "function": {"name": it.get("name"), "arguments": it.get("arguments", "{}")}}]})
            elif t == "function_call_output":
                msgs.append({"role": "tool", "tool_call_id": it.get("call_id"), "content": str(it.get("output", ""))})
            elif t == "reasoning": continue
            else: raise unsupported("input item type " + str(t))
    else:
        raise ApiError(400, "invalid_request_error", "input must be a string or a list")
    if not msgs: raise ApiError(400, "invalid_request_error", "input is empty")
    if b.get("previous_response_id") or b.get("conversation"): raise unsupported("server-side conversation state (stateless server)")
    if (b.get("reasoning") or {}).get("effort") not in (None, "none", "minimal", "low", "medium", "high"):
        raise ApiError(400, "invalid_request_error", "Invalid reasoning.effort")
    bb = dict(b); bb["tools"] = _fn_tools_resp(b.get("tools"))
    fmt = (b.get("text") or {}).get("format")
    if fmt:
        bb["response_format"] = {"type": "json_schema", "json_schema": {k: fmt[k] for k in ("name", "schema", "strict") if k in fmt}} \
            if fmt.get("type") == "json_schema" else ({"type": "json_object"} if fmt.get("type") == "json_object" else None)
    return _core_payload(bb, msgs)


def responses_response(core, model, rid, req):
    msg, fr, u = _choice(core)
    out, status, inc = [], "completed", None
    if fr == "length": status, inc = "incomplete", {"reason": "max_output_tokens"}
    text = msg.get("content") or ""
    if text:
        out.append({"id": "msg_" + rid, "type": "message", "status": "completed", "role": "assistant",
                    "content": [{"type": "output_text", "text": text, "annotations": []}]})
    for i, tc in enumerate(msg.get("tool_calls") or []):
        out.append({"id": "fc_%s_%d" % (rid, i), "type": "function_call", "status": "completed",
                    "call_id": tc.get("id") or "call_%s_%d" % (rid, i), "name": tc["function"]["name"],
                    "arguments": tc["function"].get("arguments") or "{}"})
    return {"id": "resp_" + rid, "object": "response", "created_at": int(time.time()), "status": status,
            "incomplete_details": inc, "error": None, "model": model, "output": out,
            "output_text": text, "parallel_tool_calls": False, "store": False,
            "usage": {"input_tokens": u.get("prompt_tokens", 0), "output_tokens": u.get("completion_tokens", 0),
                      "total_tokens": u.get("total_tokens", 0)}}


# ---------- Anthropic Messages ----------
def messages_request(b):
    if b.get("thinking") and (b["thinking"] or {}).get("type") == "enabled":
        raise ApiError(400, "invalid_request_error", "thinking is not supported by this server", etype="invalid_request_error")
    msgs = []
    sysm = b.get("system")
    if sysm:
        msgs.append({"role": "system", "content": sysm if isinstance(sysm, str) else "".join(p.get("text", "") for p in sysm)})
    for m in b.get("messages") or []:
        role, c = m.get("role"), m.get("content")
        if role not in ("user", "assistant"): raise ApiError(400, "invalid_request_error", "Invalid role")
        if isinstance(c, str): msgs.append({"role": role, "content": c}); continue
        text, calls, results = [], [], []
        for p in c or []:
            t = p.get("type")
            if t == "text": text.append(p.get("text", ""))
            elif t == "tool_use":
                calls.append({"id": p["id"], "type": "function", "function": {"name": p["name"], "arguments": json.dumps(p.get("input") or {})}})
            elif t == "tool_result":
                cc = p.get("content")
                results.append({"role": "tool", "tool_call_id": p["tool_use_id"],
                                "content": cc if isinstance(cc, str) else "".join(x.get("text", "") for x in cc or [])})
            else: raise unsupported("content block " + str(t))
        msgs.extend(results)
        if text or calls:
            e = {"role": role, "content": "".join(text)}
            if calls: e["tool_calls"] = calls
            msgs.append(e)
    if not b.get("messages"): raise ApiError(400, "invalid_request_error", "messages is required")
    mt = b.get("max_tokens")
    if not isinstance(mt, int) or mt < 1: raise ApiError(400, "invalid_request_error", "max_tokens is required")
    tools = [{"type": "function", "function": {"name": t["name"], "description": t.get("description", ""),
              "parameters": t.get("input_schema") or {"type": "object", "properties": {}}}}
             for t in (b.get("tools") or []) if t.get("type") in (None, "custom")]
    if len(tools) != len(b.get("tools") or []): raise unsupported("server tools")
    bb = {"model": b.get("model"), "max_tokens": mt, "temperature": b.get("temperature"), "top_p": b.get("top_p"),
          "stop": b.get("stop_sequences"), "stream": b.get("stream"), "tools": tools}
    tc = b.get("tool_choice")
    if tc:
        bb["tool_choice"] = {"auto": "auto", "any": "required", "none": "none"}.get(tc.get("type")) or \
            {"type": "function", "function": {"name": tc.get("name")}}
    return _core_payload(bb, msgs)


def messages_response(core, model, rid):
    msg, fr, u = _choice(core)
    blocks = []
    if msg.get("content"): blocks.append({"type": "text", "text": msg["content"]})
    for tc in msg.get("tool_calls") or []:
        try: inp = json.loads(tc["function"].get("arguments") or "{}")
        except ValueError: inp = {}
        blocks.append({"type": "tool_use", "id": tc.get("id") or "toolu_" + uuid.uuid4().hex[:16],
                       "name": tc["function"]["name"], "input": inp})
    sr = "tool_use" if msg.get("tool_calls") else ("max_tokens" if fr == "length" else "end_turn")
    return {"id": "msg_" + rid, "type": "message", "role": "assistant", "model": model, "content": blocks or [{"type": "text", "text": ""}],
            "stop_reason": sr, "stop_sequence": None,
            "usage": {"input_tokens": u.get("prompt_tokens", 0), "output_tokens": u.get("completion_tokens", 0)}}
