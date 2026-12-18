"""Exact arithmetic programs: the model formulates, Aurora computes.

A language model writes the solution of a numeric problem as a tiny program of assignments; this module EVALUATES it with
exact rational arithmetic (fractions.Fraction). Nothing is executed: the source is parsed with `ast` and only a closed
grammar is interpreted, so this needs no sandbox and runs the same on Windows and Linux.

Grammar: statements `name = expr` and a final bare `expr` (optional); expressions are numbers, names already assigned,
+ - * / // % ** (unary + -), parentheses, and calls to round, min, max, abs, floor, ceil. The result is the variable
`answer` if assigned, else the value of the last statement.
Limits (cost bounds checked BEFORE each operation): source size, statements, AST nodes, integer exponent size, and bit length
of every intermediate numerator/denominator.
"""
import ast, math
from fractions import Fraction

MAX_SOURCE, MAX_STMTS, MAX_NODES, MAX_BITS, MAX_EXP = 4000, 60, 800, 4096, 64
FUNCS = {"round", "min", "max", "abs", "floor", "ceil"}


class ExactError(ValueError):
    pass


def _num(node):
    v = node.value
    if isinstance(v, bool) or not isinstance(v, (int, float)): raise ExactError("only numbers are allowed")
    if isinstance(v, float):
        if not math.isfinite(v): raise ExactError("non-finite number")
        return Fraction(repr(v))                   # the decimal the model wrote (0.1 -> 1/10), not the binary float
    return _bound(Fraction(v))


def _bound(f):
    if f.numerator.bit_length() > MAX_BITS or f.denominator.bit_length() > MAX_BITS: raise ExactError("number too large")
    return f


def _round(x, nd=None):
    if nd is None: return Fraction(round(x))
    if nd.denominator != 1 or not -12 <= nd <= 12: raise ExactError("round(): digits must be a small integer")
    return Fraction(round(x, int(nd)))


CALLS = {"round": _round, "min": lambda *a: min(a), "max": lambda *a: max(a), "abs": lambda x: abs(x),
         "floor": lambda x: Fraction(math.floor(x)), "ceil": lambda x: Fraction(math.ceil(x))}


def _pow(a, b):
    if b.denominator != 1: raise ExactError("only integer exponents")
    if abs(b) > MAX_EXP: raise ExactError("exponent too large")
    if a == 0 and b < 0: raise ExactError("division by zero")
    if abs(a.numerator).bit_length() * abs(int(b)) > MAX_BITS or a.denominator.bit_length() * abs(int(b)) > MAX_BITS:
        raise ExactError("number too large")
    return a ** int(b)


def _div(a, b, op):
    if b == 0: raise ExactError("division by zero")
    return op(a, b)


BIN = {ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b, ast.Mult: lambda a, b: a * b,
       ast.Div: lambda a, b: _div(a, b, lambda x, y: x / y), ast.FloorDiv: lambda a, b: _div(a, b, lambda x, y: Fraction(x // y)),
       ast.Mod: lambda a, b: _div(a, b, lambda x, y: x % y), ast.Pow: _pow}


def _eval(node, env):
    if isinstance(node, ast.Constant): return _num(node)
    if isinstance(node, ast.Name):
        if node.id not in env: raise ExactError("unknown name: %s" % node.id[:40])
        return env[node.id]
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        v = _eval(node.operand, env); return -v if isinstance(node.op, ast.USub) else v
    if isinstance(node, ast.BinOp) and type(node.op) in BIN:
        return _bound(BIN[type(node.op)](_eval(node.left, env), _eval(node.right, env)))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FUNCS and not node.keywords:
        if not node.args or len(node.args) > 8: raise ExactError("bad call")
        return _bound(CALLS[node.func.id](*[_eval(a, env) for a in node.args]))
    raise ExactError("not allowed: %s" % type(node).__name__)


def evaluate(source):
    """Returns (value: Fraction, env: dict). Raises ExactError for anything outside the grammar or the limits."""
    try: return _evaluate(source)
    except (RecursionError, MemoryError, OverflowError) as e: raise ExactError("program too complex: %s" % type(e).__name__)


def _evaluate(source):
    if not isinstance(source, str) or len(source) > MAX_SOURCE: raise ExactError("program too long")
    try: tree = ast.parse(source, mode="exec")
    except (SyntaxError, ValueError) as e: raise ExactError("syntax error: %s" % str(e)[:80])
    if sum(1 for _ in ast.walk(tree)) > MAX_NODES: raise ExactError("program too large")
    if not tree.body or len(tree.body) > MAX_STMTS: raise ExactError("program must have 1..%d statements" % MAX_STMTS)
    env, last = {}, None
    for st in tree.body:
        if isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name):
            if st.targets[0].id in FUNCS: raise ExactError("cannot assign to a function name")
            last = env[st.targets[0].id] = _eval(st.value, env)
        elif isinstance(st, ast.Expr): last = _eval(st.value, env)
        else: raise ExactError("not allowed: %s" % type(st).__name__)
    if "answer" in env: return env["answer"], env
    if last is None: raise ExactError("no result")
    return last, env


def to_text(f):
    """Integer if exact, else a decimal with up to 6 places (exact value kept separately by the caller)."""
    if f.denominator == 1: return str(f.numerator)
    s = "%.6f" % (f.numerator / f.denominator); return s.rstrip("0").rstrip(".")
