"""Machine-readable input schemas for engine contracts (protocol v2). EXPERIMENTAL, stdlib only.

A contract may carry "input_schema": a JSON Schema written in the SUBSET below. It is used for two things only:
  1. to describe a tool to a planner model in a form a machine can read (instead of the prose in "input");
  2. to explain a refusal field by field (path, what was expected), so a repair turn can be precise.
It does NOT decide what an engine accepts: the engine's own parser stays the authority. The schema is tested for drift
against the engines (every input an engine accepts must validate; tests/test_p5_input_schema.py).

Supported keywords (anything else raises SchemaError, never silently ignored):
  type (string|integer|number|boolean|object|array|null, or a list of them), properties, required, additionalProperties
  (boolean only), items, minItems, maxItems, enum, const, pattern, minLength, maxLength, minimum, maximum, anyOf, oneOf,
  $ref (local "#/$defs/<name>" only), $defs, title, description, examples, default is NOT supported (engines have no defaults).
"""
import re

KEYWORDS = {"type", "properties", "required", "additionalProperties", "items", "minItems", "maxItems", "enum", "const",
            "pattern", "minLength", "maxLength", "minimum", "maximum", "anyOf", "oneOf", "$ref", "$defs", "title",
            "description", "examples", "$schema", "$id"}
TYPES = {"string", "integer", "number", "boolean", "object", "array", "null"}
MAX_ERRORS = 20


class SchemaError(ValueError):
    pass


def check_schema(s, path="#", root=None):
    """Raise SchemaError if the schema uses anything outside the supported subset or a dangling $ref."""
    root = s if root is None else root
    if not isinstance(s, dict): raise SchemaError("%s: a schema must be an object" % path)
    bad = set(s) - KEYWORDS
    if bad: raise SchemaError("%s: unsupported keyword(s) %s" % (path, sorted(bad)))
    t = s.get("type")
    if t is not None:
        ts = t if isinstance(t, list) else [t]
        if not ts or any(x not in TYPES for x in ts): raise SchemaError("%s: bad type %r" % (path, t))
    if "additionalProperties" in s and not isinstance(s["additionalProperties"], bool):
        raise SchemaError("%s: additionalProperties must be a boolean" % path)
    if "pattern" in s: re.compile(s["pattern"])
    if "$ref" in s: _resolve(root, s["$ref"], path)
    for k, v in (s.get("properties") or {}).items(): check_schema(v, "%s/properties/%s" % (path, k), root)
    for k, v in (s.get("$defs") or {}).items(): check_schema(v, "%s/$defs/%s" % (path, k), root)
    if "items" in s: check_schema(s["items"], path + "/items", root)
    for kw in ("anyOf", "oneOf"):
        if kw in s:
            if not isinstance(s[kw], list) or not s[kw]: raise SchemaError("%s/%s: non-empty list" % (path, kw))
            for i, sub in enumerate(s[kw]): check_schema(sub, "%s/%s/%d" % (path, kw, i), root)
    if not isinstance(s.get("required", []), list): raise SchemaError("%s: required must be a list" % path)
    return True


def _resolve(root, ref, path="#"):
    m = re.fullmatch(r"#/\$defs/([A-Za-z0-9_]+)", ref or "")
    if not m or m.group(1) not in (root.get("$defs") or {}): raise SchemaError("%s: unresolvable $ref %r (only #/$defs/<name>)" % (path, ref))
    return root["$defs"][m.group(1)]


def _type_ok(v, t):
    if t == "string": return isinstance(v, str)
    if t == "integer": return isinstance(v, int) and not isinstance(v, bool)
    if t == "number": return isinstance(v, (int, float)) and not isinstance(v, bool)
    if t == "boolean": return isinstance(v, bool)
    if t == "object": return isinstance(v, dict)
    if t == "array": return isinstance(v, list)
    return v is None


def _desc(s):
    """Short human/model-readable statement of what a schema expects."""
    if "const" in s: return "the value %s" % _j(s["const"])
    if "enum" in s: return "one of %s" % ", ".join(_j(x) for x in s["enum"])
    t = s.get("type")
    out = "/".join(t) if isinstance(t, list) else (t or "a value")
    if s.get("pattern"): out += " matching %s" % s["pattern"]
    if s.get("required"): out += " with keys %s" % ", ".join(s["required"])
    if s.get("description"): out += " (%s)" % s["description"][:160]
    return out


def _j(x):
    import json
    return json.dumps(x, ensure_ascii=False)


def validate(value, schema):
    """-> list of errors [{"path", "code", "expected", "message"}] (empty = valid). Paths are like $.items[0].width.value."""
    check_schema(schema)
    errs = []
    _v(value, schema, schema, "$", errs)
    return errs[:MAX_ERRORS]


def _err(errs, path, code, expected, message):
    if len(errs) < MAX_ERRORS: errs.append({"path": path, "code": code, "expected": expected, "message": message})


def _v(v, s, root, path, errs):
    if "$ref" in s: return _v(v, _resolve(root, s["$ref"]), root, path, errs)
    for kw in ("anyOf", "oneOf"):
        if kw in s:
            results = []
            for sub in s[kw]:
                e = []; _v(v, sub, root, path, e); results.append(e)
            ok = sum(1 for e in results if not e)
            if (kw == "anyOf" and ok == 0) or (kw == "oneOf" and ok != 1):
                if kw == "oneOf" and ok > 1:
                    _err(errs, path, "ambiguous", "exactly one alternative", "%s matches more than one alternative" % path)
                else:                                   # report the alternative that got furthest (fewest errors)
                    best = min(results, key=len)          # the alternative that got furthest (fewest errors) explains best
                    alts = " | ".join(_desc(sub if "$ref" not in sub else _resolve(root, sub["$ref"])) for sub in s[kw])
                    if best and all(e["path"] != path for e in best): errs.extend(best[:MAX_ERRORS - len(errs)])
                    else: _err(errs, path, "no_alternative", alts, "%s matches none of: %s" % (path, alts))
            if len(s) == 1 or set(s) <= {kw, "description", "title", "examples"}: return
    t = s.get("type")
    if t is not None:
        ts = t if isinstance(t, list) else [t]
        if not any(_type_ok(v, x) for x in ts):
            return _err(errs, path, "wrong_type", _desc(s), "%s must be %s, got %s" % (path, "/".join(ts), type(v).__name__))
    if "const" in s and v != s["const"]:
        return _err(errs, path, "wrong_value", _desc(s), "%s must be %s" % (path, _j(s["const"])))
    if "enum" in s and v not in s["enum"]:
        return _err(errs, path, "not_allowed", _desc(s), "%s must be one of %s, got %s" % (path, ", ".join(_j(x) for x in s["enum"]), _j(v)[:60]))
    if isinstance(v, str):
        if "pattern" in s and not re.fullmatch(s["pattern"], v):
            _err(errs, path, "bad_format", _desc(s), "%s = %s does not match %s" % (path, _j(v)[:60], s["pattern"]))
        if len(v) < s.get("minLength", 0): _err(errs, path, "too_short", _desc(s), "%s is too short" % path)
        if "maxLength" in s and len(v) > s["maxLength"]: _err(errs, path, "too_long", _desc(s), "%s is too long" % path)
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if "minimum" in s and v < s["minimum"]: _err(errs, path, "too_small", _desc(s), "%s = %s < %s" % (path, v, s["minimum"]))
        if "maximum" in s and v > s["maximum"]: _err(errs, path, "too_large", _desc(s), "%s = %s > %s" % (path, v, s["maximum"]))
    if isinstance(v, dict):
        props = s.get("properties") or {}
        for k in s.get("required", []):
            if k not in v:
                sub = props.get(k, {})
                sub = _resolve(root, sub["$ref"]) if "$ref" in sub else sub
                _err(errs, "%s.%s" % (path, k), "missing", _desc(sub), "%s.%s is required: %s" % (path, k, _desc(sub)))
        if s.get("additionalProperties") is False:
            for k in v:
                if k not in props: _err(errs, "%s.%s" % (path, k), "unexpected", "no such key", "%s.%s is not a known key" % (path, k))
        for k, sub in props.items():
            if k in v: _v(v[k], sub, root, "%s.%s" % (path, k), errs)
    if isinstance(v, list):
        if len(v) < s.get("minItems", 0): _err(errs, path, "too_few", "at least %d items" % s["minItems"], "%s needs at least %d item(s)" % (path, s["minItems"]))
        if "maxItems" in s and len(v) > s["maxItems"]: _err(errs, path, "too_many", "at most %d items" % s["maxItems"], "%s has more than %d items" % (path, s["maxItems"]))
        if "items" in s:
            for i, x in enumerate(v): _v(x, s["items"], root, "%s[%d]" % (path, i), errs)
