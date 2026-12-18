"""Scoring for reason-v1 (PROTOCOL.md). Only the LAST line "RESPOSTA: <valor>" is read; code items are graded by tests.

grade(item, oracle, reply, run=None) -> {"outcome": "correct"|"abstained"|"wrong", "value": parsed value or None, ...}
An abstention on an unanswerable item is correct. A reply without a RESPOSTA line (or with an unreadable value) is wrong.
"""
import re
from fractions import Fraction

ANS = re.compile(r"^[ \t>*_#-]*RESPOSTA[ \t*_]*[:：][ \t]*(.*?)[ \t]*$", re.I | re.M)
ABSTAIN = re.compile(r"\bSEM[_ ]DADOS\b", re.I)
# a dot is a thousands separator only when unambiguous: 2+ groups ("1.234.567") or a decimal comma ("1.588,55")
THOUS = r"-?\d{1,3}(?:(?:\.\d{3}){2,}|(?:\.\d{3})+,\d+)(?![\d.])"
NUM = re.compile(r"(?:" + THOUS + r")|-?\d+(?:[.,]\d+)?(?:\s*/\s*\d+)?")
FRAC = re.compile(r"\\[dt]?frac\s*\{\s*(-?\d+)\s*\}\s*\{\s*(\d+)\s*\}")
CHOICE = re.compile(r"^[\s(\[*_]*([A-D])(?![A-Za-z])")
CODE = re.compile(r"```(?:python|py)?[ \t]*\n(.*?)```", re.S)


def answer_line(reply):
    m = ANS.findall(reply or "")
    return m[-1] if m else None


def clean(v):
    v = FRAC.sub(r"\1/\2", v)
    v = re.sub(r"\\boxed\{([^{}]*)\}", r"\1", v)
    v = v.replace("{,}", ",").replace("$", "").replace("**", "").replace("\\,", "").replace("\u00a0", " ")
    v = re.sub(r"(?<=\d) (?=\d{3}\b)", "", v)       # "12 000" -> "12000"
    return v.strip()


def parse_number(v):
    m = NUM.search(clean(v))
    if not m: return None
    t = m.group(0).replace(" ", "")
    if "/" in t:
        a, b = t.split("/")
        return Fraction(int(a), int(b)) if int(b) else None
    if re.fullmatch(THOUS, t): t = t.replace(".", "")
    return Fraction(t.replace(",", "."))


def close(x, o):
    return abs(x - o) <= max(Fraction(6, 1000), abs(o) / 100000)


def grade(item, oracle, reply, run=None):
    at = item["answer_type"]
    if at == "code":
        blocks = [b for b in CODE.findall(reply or "") if ("def %s" % item["function_name"]) in b]
        if not blocks:   # v1.1 A2 fix 1 (calib): unfenced code, from the last `def <name>` to the end of the reply
            k = (reply or "").rfind("def %s" % item["function_name"])
            if k >= 0: blocks = [reply[k:]]
        if not blocks: return {"outcome": "wrong", "value": None, "why": "no code block defining the function"}
        ns = {}; exec(item["solution"], ns)
        prog = blocks[-1] + "\n\n" + "\n".join(ns["TESTS"]) + "\nprint('ALL_TESTS_PASSED')\n"
        r = run(prog, timeout=10)
        ok = r["status"] == "ok" and "ALL_TESTS_PASSED" in r["stdout"]
        return {"outcome": "correct" if ok else "wrong", "value": None, "sandbox": r["status"], "stderr_tail": r["stderr"][-300:]}
    line = answer_line(reply)
    if line is None: return {"outcome": "wrong", "value": None, "why": "no RESPOSTA line"}
    if ABSTAIN.search(line):
        return {"outcome": "correct" if not item["answerable"] else "abstained", "value": "SEM_DADOS"}
    if not item["answerable"]: return {"outcome": "wrong", "value": clean(line)[:40], "why": "answered an unanswerable item"}
    if at == "choice":
        m = CHOICE.match(clean(line))
        v = m.group(1).upper() if m else None
        return {"outcome": "correct" if v == oracle["answer"] else "wrong", "value": v}
    x = parse_number(line)
    if x is None: return {"outcome": "wrong", "value": None, "why": "no number in RESPOSTA line"}
    o = Fraction(oracle["answer"])
    return {"outcome": "correct" if close(x, o) else "wrong", "value": str(float(x))}
