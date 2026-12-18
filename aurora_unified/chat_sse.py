"""Buffered SSE wire compatibility; never bypasses Core/Guardian inference."""
import json
from errors import ApiError


def encode_completion(result, include_usage=False):
    def event(choices, usage=None):
        obj = {k: result[k] for k in ("id", "created", "model")}
        obj.update(object="chat.completion.chunk", choices=choices)
        if include_usage:
            obj["usage"] = usage
        return "data: " + json.dumps(obj, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n\n"

    def choice(delta, finish=None):
        return [{"index": 0, "delta": delta, "finish_reason": finish}]

    try:
        ch = result["choices"][0]
        msg = ch["message"]
        events = [event(choice({"role": "assistant", "content": ""}))]
        if msg.get("content") is not None:
            if not isinstance(msg["content"], str):
                raise ValueError("invalid content")
            events.append(event(choice({"content": msg["content"]})))
        calls = msg.get("tool_calls") or []
        if calls:
            deltas = []
            for i, tc in enumerate(calls):
                f = tc["function"]
                if not all(isinstance(v, str) for v in (tc["id"], f["name"], f["arguments"])):
                    raise ValueError("invalid tool call")
                deltas.append({"index": i, "id": tc["id"], "type": "function", "function": {"name": f["name"], "arguments": f["arguments"]}})
            events.append(event(choice({"tool_calls": deltas})))
        events.append(event(choice({}, ch["finish_reason"])))
        if include_usage:
            events.append(event([], result["usage"]))
        return ("".join(events) + "data: [DONE]\n\n").encode("utf-8")
    except (ValueError, KeyError, TypeError, IndexError, UnicodeError):
        raise ApiError(502, "bad_gateway", "Unexpected response from core")
