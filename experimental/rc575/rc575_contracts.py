"""Check Python function contracts and attempt bounded local repairs."""
import ast
import json
from dataclasses import dataclass

from rc575_generate import generate
from rc575_sandbox import run_guest
from rc575_symbolic import normalize_indexed_input, promote_global_uniqueness

# The host independently compares values. The guest only receives inputs.
HARNESS = """
import json as _json
def _pack(value):
    kind = type(value)
    if kind in (list, tuple):
        return [kind.__name__, [_pack(item) for item in value]]
    if kind in (str, int, float, bool, type(None)):
        return [kind.__name__, value]
    raise TypeError("unsupported result type")
_scope = {}
exec(_source, _scope)
_arg = iter(_input) if _one_pass else _input
_value = _scope[_entry](_arg, *_extra)
print(_json.dumps([_pack(_value), _pack(_input)], allow_nan=False))
"""


@dataclass(frozen=True)
class Case:
    requirement: str
    values: list
    expected: object
    extra: tuple = ()
    one_pass: bool = True


def pack(value):
    if type(value) in (list, tuple):
        return [type(value).__name__, [pack(item) for item in value]]
    return [type(value).__name__, value]


def check(source, entry, case):
    settings = dict(source=source, entry=entry, input=case.values, extra=case.extra,
                    one_pass=case.one_pass)
    program = "".join(f"_{key} = {value!r}\n" for key, value in settings.items())
    result = run_guest(program + HARNESS)
    if result["exit_code"] != 0:
        lines = result["stderr"].strip().splitlines()
        error_type = lines[-1].partition(":")[0] if lines else ""
        known_errors = ("IndexError", "TypeError", "ValueError", "KeyError",
                        "NameError", "AttributeError", "MemoryError", "ZeroDivisionError")
        issue = result["trap"] or (error_type if error_type in known_errors else "guest exited unsuccessfully")
    else:
        try:
            actual = json.loads(result["stdout"])
        except (ValueError, RecursionError):
            issue = "guest output missing or invalid"
        else:
            if actual == [pack(case.expected), pack(case.values)]:
                return None
            issue = "incorrect result type, value, ordering or input mutation"
    return {"requirement": case.requirement, "issue": issue}


def validate_entry(source, entry):
    return any(isinstance(node, ast.FunctionDef) and node.name == entry
               for node in ast.parse(source).body)


def repair(task, entry, initial, public_cases, models, *, representation=None, global_uniqueness=False):
    """Select a draft using public checks, without accessing acceptance cases."""
    candidate = initial
    attempts = []
    for model in (None, *models):
        if model is not None:
            diagnosis = "\n".join(f"- {row['requirement']}: {row['issue']}"
                                  for row in attempts[-1]["failures"])
            prompt = (f"{task}\nRequired function name: {entry}.\n"
                      f"Observed contract failures:\n{diagnosis[:900]}\n"
                      "Trace empty, one-pass and boundary inputs mentally. ")
            if model == models[0]:
                prompt += f"Revise this previous candidate:\n{candidate[:1600]}"
            else:
                prompt += "Design a fresh implementation directly from the contract."
            try:
                candidate = generate(prompt, model=model)
            except (OSError, ValueError, SyntaxError, RecursionError) as error:
                attempts.append({"model": model, "source": None,
                                 "failures": [{"requirement": "valid module",
                                               "issue": str(error)[:160]}]})
                continue
        failures = ([failure for case in public_cases
                     if (failure := check(candidate, entry, case)) is not None]
                    if validate_entry(candidate, entry) else
                    [{"requirement": "named function", "issue": "missing top-level function"}])
        attempts.append({"model": model, "source": candidate, "failures": failures})
        if not failures:
            return candidate, attempts
        if representation is not None and validate_entry(candidate, entry):
            revised = normalize_indexed_input(candidate, entry, representation)
            if revised is not None:
                failures = [failure for case in public_cases
                            if (failure := check(revised, entry, case)) is not None]
                attempts.append({"model": None, "rule": representation.value,
                                 "source": revised, "failures": failures})
                if not failures:
                    return revised, attempts
        if global_uniqueness:
            revised = promote_global_uniqueness(candidate, entry)
            if revised is not None:
                failures = [failure for case in public_cases
                            if (failure := check(revised, entry, case)) is not None]
                attempts.append({"model": None, "rule": "global_uniqueness",
                                 "source": revised, "failures": failures})
                if not failures:
                    return revised, attempts

    return None, attempts
