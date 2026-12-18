"""Deterministic, role-bound reading of derivative/integral inputs from free text (closes the 'unverified' gap of F02).

Before this module the science route only checked that every number the LLM returned was PRESENT in the text, so nodes and
values could be swapped and the run was labelled 'unverified'. Here each list is bound to its role by a keyword written in
the text ("nós"/"nodes", "valores"/"values", "em x =", "de a a b", ...). The LLM reading is then only a CONFIRMATION: it
must agree exactly (same operation, same Decimal lists in the same order, same point/bounds/order) or the run abstains.
Anything missing, repeated or ambiguous -> ok False. For ABSTAIN_REASONS (ambiguous, repeated, unequal-length or duplicate-node lists; unread order cue)
the orchestrator abstains; for the rest (e.g. no role keywords) it keeps the previous presence-only behaviour ('unverified'). Stdlib only; no I/O.

List rule (PT decimal comma vs list comma): items may be separated by ';', by spaces, or by ','. With ',' the items must
use '.' as decimal mark, and these ','-lists are AMBIGUOUS and never guessed: exactly two items ("0,5"); commas with and
without a following space mixed ("1,2, 3,4"); no spaces and an even number of items ("1,5,2,5").
Order rule: the derivative order defaults to 1 only when the text has no order cue; a cue that is not read unambiguously
(e.g. "quarta derivada", contradictory orders, order > 3) abstains.
"""
import re
from decimal import Decimal

import units

_N = r"[-−]?\d+(?:[.,]\d+)?"
_LIST = r"(%s(?:\s*[;,]\s*%s|\s+%s)*)" % (_N, _N, _N)
NODES = re.compile(r"(?<![a-z])(?:nos|nodes|abcissas|abscissas)\s*[:=]?\s*" + _LIST)
VALUES = re.compile(r"(?<![a-z])(?:valores|values|ordenadas|ordinates)\s*[:=]?\s*" + _LIST)
POINT = re.compile(r"(?<![a-z])(?:em|at|no ponto|ponto)\s*(?:x\s*=\s*)?(" + _N + r")(?![\d.,]*\s*[;,]?\s*\d)")
BOUNDS = re.compile(r"(?<![a-z])(?:de|from|entre|between|limites)\s*(?:x\s*=\s*)?(" + _N + r")\s*(?:a|ate|to|e|and)\s*(?:x\s*=\s*)?(" + _N + r")(?![\d.,])")
DERIV = re.compile(r"(?<![a-z])(?:derivada|derivative|derivar)(?![a-z])")
INTEG = re.compile(r"(?<![a-z])(?:integral|integrar|integrate)(?![a-z])")
_DER = r"(?:derivada|derivative)"
_ORDW = {"primeira": 1, "first": 1, "segunda": 2, "second": 2, "terceira": 3, "third": 3}
_ORDW_RX = "|".join(_ORDW)
ORDER_FORMS = [re.compile(r"(?<![a-z])(%s)\s+%s" % (_ORDW_RX, _DER)),            # segunda derivada
               re.compile(r"%s\s+(%s)(?![a-z])" % (_DER, _ORDW_RX)),              # derivada segunda
               re.compile(r"(?<![a-z])(?:ordem|order)\s*[:=]?\s*(\d+)(?![\d.,])"),  # derivada de ordem 2
               re.compile(r"(?<![\w.,])(\d)\s*(?:a|\.a|o|\.o|st|nd|rd|th)\s+%s" % _DER)]  # 2a derivada, 2nd derivative
# Any of these words means the text talks about the ORDER; if no form above reads it unambiguously, abstain.
ORDER_CUE = re.compile(r"(?<![a-z])(?:ordem|order|primeira|segunda|terceira|quarta|quinta|sexta|setima|oitava|first|second|third|"
                       r"fourth|fifth|sixth|seventh|eighth|nth|enesima|dupla|double|tripla|triple)(?![a-z])|\d\s*(?:a|\.a|o|\.o|st|nd|rd|th)\s+" + _DER)
MAX_ORDER = 3


def _order(f):
    """-> (order, None) or (None, reason). Default 1 only when the text has NO order cue at all."""
    found = set()
    for rx in ORDER_FORMS:
        for m in rx.finditer(f):
            g = m.group(1)
            found.add(_ORDW[g] if g in _ORDW else int(g))
    if not found:
        return (None, "a ordem da derivada é mencionada mas não foi lida sem ambiguidade") if ORDER_CUE.search(f) else (1, None)
    if len(found) > 1: return None, "ordens da derivada contraditórias no texto: %s" % sorted(found)
    k = found.pop()
    if not 1 <= k <= MAX_ORDER: return None, "ordem %d não suportada (1 a %d)" % (k, MAX_ORDER)
    return k, None


# resolve() reasons that mean the text names the roles but cannot be read unambiguously: the orchestrator ABSTAINS.
# Every other reason (no role keywords, operation unclear, missing point/bounds, ...) keeps the presence-only path.
ABSTAIN_REASONS = frozenset({"ambiguous_nodes", "ambiguous_values", "repeated_nodes", "repeated_values", "order", "length", "duplicate_nodes",
                             "ambiguous_operation", "ambiguous_point", "ambiguous_bounds"})


def _no(reason, message):
    return {"ok": False, "reason": reason, "message": message}


def _num(tok, allow_comma):
    t = tok.replace("−", "-")
    if "," in t and not allow_comma: return None
    v, st = units.parse_number(t.replace(",", ".") if allow_comma else t)
    return v if st == "ok" else None


def _list(raw):
    """-> (list[Decimal] | None, reason)"""
    raw = raw.strip()
    if ";" in raw:
        items, comma_dec = [x.strip() for x in raw.split(";")], True
    elif "," in raw:
        items, comma_dec = [x.strip() for x in raw.split(",")], False
        seps = set(re.findall(r",(\s*)", raw))
        if len(items) == 2: return None, "ambiguous ','-list of two items (decimal comma or two values?): use ';' or spaces"
        if len({bool(x) for x in seps}) > 1:
            return None, "ambiguous ','-list: some commas are followed by a space and some are not (decimal comma?): use ';' or spaces"
        if not any(seps) and len(items) % 2 == 0:
            return None, "ambiguous ','-list without spaces and an even number of items (could be decimal commas): use ';' or spaces"
    else:
        items, comma_dec = raw.split(), False
    out = [_num(x, comma_dec) for x in items]
    if any(v is None for x, v in zip(items, out)): return None, "invalid number in list"
    return out, None


def _once(rx, f):
    m = list(rx.finditer(f))
    return m[0] if len(m) == 1 else (None if not m else "many")


def resolve(text):
    """-> {ok True, operation, nodes, values, point|bounds, order, provenance} or {ok False, reason, message}."""
    f = units.fold(text or "")
    d, i = bool(DERIV.search(f)), bool(INTEG.search(f))
    if d and i: return _no("ambiguous_operation", "o texto pede derivada e integral; indique apenas uma operação")
    if not (d or i): return _no("operation", "não é claro se é derivada ou integral")
    op = "derivative" if d else "integral"
    prov = {}
    lists = {}
    for role, rx in (("nodes", NODES), ("values", VALUES)):
        m = _once(rx, f)
        if m is None: return _no("missing_" + role, "não encontrei a lista de %s identificada no texto" % ("nós" if role == "nodes" else "valores"))
        if m == "many": return _no("repeated_" + role, "a lista de %s aparece mais do que uma vez" % role)
        vals, why = _list(text[m.start(1):m.end(1)])
        if vals is None: return _no("ambiguous_" + role, why)
        lists[role] = vals; prov[role] = {"text": text[m.start(1):m.end(1)], "span": [m.start(1), m.end(1)]}
    nodes, values = lists["nodes"], lists["values"]
    if len(nodes) < 2 or len(nodes) != len(values): return _no("length", "são precisos pelo menos 2 nós e tantos valores quantos nós")
    if len(set(nodes)) != len(nodes): return _no("duplicate_nodes", "há nós repetidos")
    out = {"ok": True, "operation": op, "nodes": nodes, "values": values, "point": None, "bounds": None, "order": 1}
    taken = [tuple(prov[r]["span"]) for r in prov]
    def outside(m): return all(m.end(1) <= a or m.start(1) >= b for a, b in taken)
    if op == "derivative":
        ms = [m for m in POINT.finditer(f) if outside(m)]
        if not ms: return _no("point", "indique um único ponto de avaliação, por exemplo «em x = 1»")
        if len(ms) > 1: return _no("ambiguous_point", "o texto indica mais do que um ponto de avaliação; indique só um")
        v = _num(text[ms[0].start(1):ms[0].end(1)], True)
        if v is None: return _no("ambiguous_point", "ponto inválido")
        out["point"] = v; prov["point"] = {"text": text[ms[0].start(1):ms[0].end(1)], "span": [ms[0].start(1), ms[0].end(1)]}
        k, why = _order(f)
        if k is None: return _no("order", why)
        out["order"] = k
    else:
        ms = [m for m in BOUNDS.finditer(f) if outside(m)]
        if not ms: return _no("bounds", "indique os limites uma única vez, por exemplo «de 0 a 2»")
        if len(ms) > 1: return _no("ambiguous_bounds", "o texto indica mais do que um par de limites; indique só um")
        a, b = (_num(text[ms[0].start(k):ms[0].end(k)], True) for k in (1, 2))
        if a is None or b is None: return _no("ambiguous_bounds", "limites inválidos")
        out["bounds"] = [a, b]; prov["bounds"] = {"text": text[ms[0].start(0):ms[0].end(0)], "span": [ms[0].start(0), ms[0].end(0)]}
    out["provenance"] = prov
    return out


def _dec(x):
    if isinstance(x, bool) or x is None: return None
    v, st = units.parse_number(str(x).replace("−", "-")) if isinstance(x, str) else (Decimal(str(x)), "ok") if isinstance(x, (int, float)) else (None, "x")
    return v if st == "ok" else None


def llm_agrees(p, det):
    """The LLM parse must match the deterministic one exactly (order matters). -> (bool, [issues])"""
    if not isinstance(p, dict): return False, ["resposta do modelo não é um objeto JSON"]
    issues = []
    if p.get("operation") != det["operation"]: issues.append("operação: modelo %r, texto %r" % (p.get("operation"), det["operation"]))
    for role in ("nodes", "values"):
        got = p.get(role)
        if not isinstance(got, list) or [_dec(x) for x in got] != det[role]:
            issues.append("%s: modelo %r, texto %s" % (role, got, [str(x) for x in det[role]]))
    if det["operation"] == "derivative":
        if _dec(p.get("point")) != det["point"]: issues.append("ponto: modelo %r, texto %s" % (p.get("point"), det["point"]))
        o = p.get("order", 1)
        if _dec(1 if o is None else o) != Decimal(det["order"]): issues.append("ordem: modelo %r, texto %s" % (o, det["order"]))
    else:
        b = p.get("bounds")
        if not isinstance(b, list) or [_dec(x) for x in b] != det["bounds"]: issues.append("limites: modelo %r, texto %s" % (b, det["bounds"]))
    return not issues, issues
