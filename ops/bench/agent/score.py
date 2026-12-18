"""Pre-registered scoring for the agent task set (frozen with tasks_v1.jsonl; see PROTOCOL.md).

The LAST number in the reply is the answer. pt-PT and plain forms are read: "1.588,55", "1588,545", "1588.545", "9,58",
"479/50", and LaTeX fractions "\\frac{36}{13}" (agent-v1.1, fixed on calib before any held-out run). Correct when |x - oracle| <= 0.006, i.e. the value rounded to two decimals is accepted. No number -> wrong.
"""
import re
from fractions import Fraction

# Thousands with dots only when unambiguous (agent-v1.2): two or more groups ("1.234.567") or a decimal comma ("1.588,55"),
# and never followed by another digit. "1.875" and "45.882353" are decimals.
THOUS = r"-?\d{1,3}(?:(?:\.\d{3}){2,}|(?:\.\d{3})+,\d+)(?![\d.])"
NUM = re.compile(THOUS + r"(?:,\d+)?|-?\d+(?:[.,]\d+)?(?:/\d+)?")


def parse_number(tok):
    if "/" in tok:
        a, b = tok.split("/")
        return float(Fraction(int(a), int(b))) if int(b) else None
    if re.fullmatch(THOUS + r"(?:,\d+)?", tok): return float(tok.replace(".", "").replace(",", "."))
    return float(tok.replace(",", "."))


FRAC = re.compile(r"\\[dt]?frac\s*\{\s*(-?\d+)\s*\}\s*\{\s*(\d+)\s*\}")


def last_number(text):
    toks = NUM.findall(FRAC.sub(r"\1/\2", str(text or "")))
    return parse_number(toks[-1]) if toks else None


def correct(text, oracle):
    x = last_number(text)
    return x is not None and abs(x - oracle) <= 0.006
