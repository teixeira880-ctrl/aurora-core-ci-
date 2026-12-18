"""Shared helpers for the Phase III construction engines. Reuses construction_math (strict number/length grammar, units,
exact Fraction output) and roof._pi (Decimal Machin); adds nothing numerical of its own beyond bounded parsing, ceil and a
square root that is exact when the input is a perfect square and otherwise rounded to 1e-9 and FLAGGED."""
from decimal import Decimal, ROUND_HALF_UP, localcontext
from fractions import Fraction as F

import construction_math as cm
import evidence
import roof

Abstain = cm.Abstain
Q9 = Decimal("1e-9")


def length(q, f, lo=F(0), hi=F(10 ** 4)):
    if q is None: raise Abstain("missing_" + f.rsplit(".", 1)[-1].split("[")[0], "%s required (no default)" % f, f)
    x = F(cm._length(q, f)[0])
    if not lo <= x <= hi: raise Abstain("out_of_bounds", "%s outside [%s, %s] m" % (f, lo, hi), f)
    return x


def number(v, f, lo=F(0), hi=F(10 ** 6)):
    if v is None: raise Abstain("missing_" + f.rsplit(".", 1)[-1].split("[")[0], "%s required (no default)" % f, f)
    x = F(cm._number(v, f))
    if not lo <= x <= hi: raise Abstain("out_of_bounds", "%s outside [%s, %s]" % (f, lo, hi), f)
    return x


def declared(d, f, lo=F(0), hi=F(10 ** 6), is_length=False):
    """A technical parameter that MUST come with its source: {value[, unit], source}. -> (Fraction, evidence class)."""
    if not isinstance(d, dict) or "value" not in d:
        raise Abstain("missing_" + f.rsplit(".", 1)[-1], "%s: {value, source} from the project/manufacturer/method (no default)" % f, f)
    cls = evidence.value_class(d.get("source"))
    x = length(d, f, lo, hi) if is_length else number(d["value"], f + ".value", lo, hi)
    return x, cls


def waste(req, f="waste_pct"):
    if f not in req: raise Abstain("missing_waste", "%s: explicit ('0' if none)" % f, f)
    return number(req[f], f, F(0), F(100))


def ceil(x): return int(-(-x // 1))


def sqrt(x):
    """-> (Fraction, rounded flag). Exact for perfect squares of rationals."""
    n, d = x.numerator, x.denominator
    rn, rd = _isqrt_exact(n), _isqrt_exact(d)
    if rn is not None and rd is not None: return F(rn, rd), False
    with localcontext() as c:
        c.prec = 50
        r = (Decimal(n) / Decimal(d)).sqrt()
    return F(r.quantize(Q9, rounding=ROUND_HALF_UP)), True


def _isqrt_exact(n):
    import math
    r = math.isqrt(n)
    return r if r * r == n else None


def pi():
    return roof._pi()


def out(x): return cm._out(x)
def ident(v, f, i): return str(v or "%s%d" % (f, i))[:40]
