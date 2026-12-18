"""Exact lane of the Model Router: "the model formulates, Aurora computes".

For a math question the model writes a short arithmetic program; aurora_unified/exactmath.py evaluates it with exact
rational arithmetic, and the reply gives the computed value together with the program, so the user can check every step.
Used ONLY when the measured route table puts "exact:<alias>" first for the math category (router.py), and only where the
measurement applies: the first user turn of a conversation, without personal memory. Anywhere else the router falls back to
the plain alias.

The instruction is the benchmark's EXACT_TEMPLATE, byte for byte (ops/bench/general/protocol.py; a test checks it), so the
measured accuracy applies to what users get. Extraction follows protocol general-v4.
"""
import re

import exactmath

PREFIX = "exact:"
TEMPLATE = ("Solve the following math problem by writing a short program. Use only numbers, variable names, the operators "
            "+ - * / // % ** and parentheses, and the functions round, min, max, abs, floor, ceil. One assignment per line, "
            "with descriptive variable names. Assign the final numeric result to a variable named answer. Return only the "
            "program in a single ```python code block.\n\nProblem: {question}")
_THINK = re.compile(r"^\s*<think>\s*</think>\s*")


def base(model):
    """'exact:aurora-pro' -> 'aurora-pro'; any other id unchanged."""
    return model[len(PREFIX):] if isinstance(model, str) and model.startswith(PREFIX) else model


def is_exact(model): return isinstance(model, str) and model.startswith(PREFIX)


def prompt(question): return TEMPLATE.format(question=question.strip())


def program(text):
    """The program in the reply (first fenced block, an unterminated one, or a whole unfenced reply that parses), or None."""
    text = _THINK.sub("", text or "")
    m = re.search(r"```(?:python|py)?[ \t]*\n(.*?)```", text, re.S) or re.search(r"```(?:python|py)?[ \t]*\n(.*)$", text, re.S)
    if m: return m.group(1)
    if "```" in text: return None
    try: exactmath.evaluate(text.strip()); return text.strip()
    except exactmath.ExactError: return None


def solve(text):
    """-> (value_text, program) or raises exactmath.ExactError / ValueError('no program')."""
    code = program(text)
    if code is None: raise ValueError("no program in the reply")
    v, _ = exactmath.evaluate(code)
    return exactmath.to_text(v), code.strip()


def render(value, code):
    return ("**Resultado: %s**\n\nCalculado pela Aurora com aritmética exata, a partir deste programa escrito pelo modelo "
            "(confirma se traduz bem o enunciado):\n\n```python\n%s\n```" % (value, code))
