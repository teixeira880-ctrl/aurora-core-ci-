"""Generate bounded plan proposals with the local Ollama model."""
import json

from rc575_generate import request_json
from rc_agent import MAX_STEPS, validate

MODEL = "qwen3:4b-instruct-2507-q4_K_M"
DESCRIPTIONS = {
    "science_exact": (
        "operation integral or derivative; nodes and values arrays; integral requires bounds "
        "array; derivative requires point and integer order. Rationals may be strings like 1/2."
    ),
    "science_bounded": (
        "operation integral or derivative; nodes and values arrays; explicit curvature and "
        "tolerance, optional sample_error; bounds array for integral or point for derivative."
    ),
    "research_search": "query string containing distinctive search terms; optional limit from 1 to 5.",
    "skill_read": "id string containing an exact known 64-digit skill identifier.",
}


def plan_schema(allowed):
    reference = {
        "type": "object", "properties": {"from_step": {"type": "string"}, "field": {"type": "string"}},
        "required": ["from_step", "field"], "additionalProperties": False,
    }
    scalar = {"anyOf": [{"type": "integer"}, {"type": "string"}, reference]}
    coordinates = {"type": "array", "items": scalar, "maxItems": 12}
    science = {
        "operation": {"enum": ["derivative", "integral"]},
        "nodes": coordinates, "values": coordinates, "bounds": coordinates, "point": scalar,
    }
    definitions = {
        "science_exact": (dict(science, order={"type": "integer"}), ["operation", "nodes", "values"]),
        "science_bounded": (
            dict(science, curvature=scalar, tolerance=scalar, sample_error=scalar),
            ["operation", "nodes", "values", "curvature", "tolerance"],
        ),
        "research_search": ({"query": {"type": "string"}, "limit": {"type": "integer"}}, ["query"]),
        "skill_read": ({"id": {"type": "string"}}, ["id"]),
    }
    steps = []
    for key in allowed:
        properties, required = definitions[key]
        steps.append({
            "type": "object",
            "properties": {
                "id": {"type": "string"}, "tool": {"enum": [key]},
                "arguments": {"type": "object", "properties": properties,
                              "required": required, "additionalProperties": False},
            },
            "required": ["id", "tool", "arguments"],
            "additionalProperties": False,
        })
    return {"type": "object", "properties": {
        "steps": {"type": "array", "items": {"anyOf": steps}, "maxItems": MAX_STEPS}},
        "required": ["steps"], "additionalProperties": False}

def propose(goal, tools, scopes, timeout=90):
    if type(goal) is not str or not 1 <= len(goal.strip()) <= 500:
        raise ValueError("invalid goal")
    allowed = {key: DESCRIPTIONS[key] for key, tool in tools.items()
               if key in DESCRIPTIONS and tool.scope in scopes}
    if not allowed:
        return None
    payload = {
        "model": MODEL, "stream": False, "format": plan_schema(allowed),
        "system": (
            "Propose a read-only plan from the provided local tool catalog. "
            "Only use tools needed for the request. Copy explicit user parameters exactly. "
            "Never invent missing sample data, tolerances or skill IDs. "
            "If the supplied data are sufficient for a listed tool, return a step using it. "
            "Return an empty steps list only for an unsupported or underspecified goal. "
            "A research query needs only the requested search terms. An exact calculation "
            "with supplied samples and limits needs no curvature or tolerance. "
            "Use lower-case IDs with underscores. An argument can reference a previous "
            "result using an object with from_step and field. Tool catalog: "
            + json.dumps(allowed, ensure_ascii=True)
        ),
        "prompt": goal,
        "options": {"temperature": 0, "num_predict": 1024, "num_ctx": 4096},
    }
    response = request_json(payload, timeout)
    if type(response) is not dict or set(response) != {"steps"}:
        raise ValueError("invalid planner response")
    if response["steps"] == []:
        return None
    plan = {"goal": goal, "steps": response["steps"]}
    validate(plan, allowed)
    return plan
