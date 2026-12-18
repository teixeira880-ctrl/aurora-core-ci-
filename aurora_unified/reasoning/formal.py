"""Formulation checker: the model writes a typed formulation, Aurora checks and computes it deterministically.

Formulation (one assignment per line, unit after '#'):
    PEDIDO: <what is asked> [<unit>]
    ```calc
    comprimento = 6        # m
    largura = 4            # m
    area = comprimento * largura   # m²
    resposta = area        # m²
    ```
or `SEM_DADOS: <what is missing>`.

Named checks (all deterministic; none calls a model):
  parse      the block exists and every line is `name = expr  # unit`
  eval       exactmath evaluates it (closed grammar, exact rationals)
  grounded   every given (line whose value is a bare number) appears in the question, up to unit-conversion factors
  constants  every literal inside a calculation is a given, a conversion factor, or a small allowed constant
  used       every given is used by the answer or marked `irrelevante`
  units      every annotation is a known unit; + - min max compare equal dimensions; declared unit == inferred unit
  asked      the answer's dimension equals the unit the question asks for ("em m²", "em euros", ...)
  sign       an answer made only of length, mass or time (area, volume, duration, ...) is positive
"""
import ast, re, unicodedata
from fractions import Fraction
import exactmath
from . import units as U

BLOCK = re.compile(r"```(?:calc|python|py)?[ \t]*\n(.*?)```", re.S)
ABSTAIN = re.compile(r"^\s*\**SEM[_ ]DADOS\**\s*[:\-]?\s*(.*)$", re.I | re.M)
PEDIDO = re.compile(r"^\s*\**PEDIDO\**\s*:\s*(.*)$", re.I | re.M)
QNUM = re.compile(r"\d{1,3}(?:[  ]\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?")
# formula constants that are not data: small integers (qL²/8, n/2, ...), time/scale conversions, pi and standard gravity
ALLOWED = {Fraction(x) for x in list(range(0, 13)) + [24, 30, 52, 60, 100, 360, 365, 1000, 3600, 1000000]} | \
          {Fraction(1, 2), Fraction(1, 3), Fraction(1, 4), Fraction("9.81"), Fraction("9.8")}
FACTORS = (1, 10, 100, 1000, 60, 3600, 1000000, 12, 24)
WORDS = {"um": 1, "uma": 1, "dois": 2, "duas": 2, "três": 3, "tres": 3, "quatro": 4, "cinco": 5, "seis": 6, "sete": 7, "oito": 8,
         "nove": 9, "dez": 10, "doze": 12, "meia": Fraction(1, 2), "metade": Fraction(1, 2), "dobro": 2, "triplo": 3,
         "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
         "twelve": 12, "fifteen": 15, "twenty": 20, "thirty": 30, "fifty": 50, "hundred": 100, "half": Fraction(1, 2), "twice": 2,
         "double": 2, "triple": 3, "dozen": 12, "quarter": Fraction(1, 4), "third": Fraction(1, 3), "once": 1, "thrice": 3}
ASK = re.compile(r"(?:\bem|\bquant[oa]s)\s+(kN·m|kN\.m|kNm|kN/m|km/h|m/s|€/mês|m²|m2|m³|m3|metros quadrados|metros cúbicos|metros|m|km|cm|mm|litros|l|kg|toneladas|t|horas|h|minutos|min|"
                 r"segundos|s|dias|meses|anos|euros|€|kN|percentagem|%|unidades)(?![\wÀ-ú])", re.I)
ASK_MAP = {"metros quadrados": "m²", "metros cúbicos": "m³", "metros": "m", "toneladas": "t", "horas": "h", "minutos": "min",
           "segundos": "s", "dias": "dia", "meses": "mês", "anos": "ano", "euros": "€", "percentagem": "%", "kn.m": "kN·m", "knm": "kN·m"}


def _num(s):
    s = re.sub(r"[  ]", "", s).replace(",", ".")
    return Fraction(s)


def question_numbers(q):
    out = {_num(m.group()) for m in QNUM.finditer(q)}
    out |= {Fraction(m.group().replace(",", ".")) for m in re.finditer(r"\d{1,3},\d{3}(?![\d,])", q)}   # "1,200": also pt-PT 1.2
    low = q.lower()
    out |= {Fraction(v) for w, v in WORDS.items() if re.search(r"(?<![\wÀ-ú])%s(?![\wÀ-ú])" % w, low)}
    return out


def _grounded(v, qn, formula=True):
    """Givens (formula=False) must come from the question up to a unit-conversion factor; formula literals may also be
    standard constants (ALLOWED, pi)."""
    v = abs(v)
    if v in qn or v in (0, 1): return True
    if formula and (v in ALLOWED or abs(v - Fraction(355, 113)) < Fraction(2, 1000)): return True
    for q in qn:
        for f in FACTORS:
            if q and (v == q * f or v * f == q): return True
        if q and v == q / 100 * 100: return True
    return False


def asked_unit(question):
    ms = ASK.findall(question)
    if not ms: return None
    u = ms[-1]
    return ASK_MAP.get(u.lower(), u)


def _fold(name):
    return unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode() or name


def _fold_code(code):
    return re.sub(r"[A-Za-z_À-ú][\wÀ-ú]*", lambda m: _fold(m.group()), code)


def _clean_line(code):
    code = re.sub(r"(?<=\d),(?=\d)", ".", code)
    code = re.sub(r"(?<=\d)[  ](?=\d{3}\b)", "", code)
    return code.replace("×", "*").replace("÷", "/").replace("^", "**").replace("−", "-").replace("²", "**2").replace("³", "**3")


def extract(text):
    """-> dict(kind='formal'|'abstain'|'none', lines=[(name, code, unit, comment)], pedido, missing)."""
    t = text or ""
    blocks = BLOCK.findall(t)
    a = ABSTAIN.search(t)
    p = PEDIDO.search(t)
    if not blocks:
        return {"kind": "abstain" if a else "none", "missing": a.group(1).strip()[:200] if a else "", "lines": [], "pedido": p.group(1).strip() if p else ""}
    lines, bad = [], []
    for raw in blocks[-1].splitlines():
        s = raw.strip()
        if not s or s.startswith("#"): continue
        code, _, com = s.partition("#")
        m = re.match(r"^([A-Za-z_À-ú][\wÀ-ú]*)\s*=\s*(.+?)\s*$", code)
        if not m: bad.append(s[:80]); continue
        unit = com.strip()
        irr = bool(re.search(r"irrelevante", unit, re.I))
        unit = re.split(r"\s+(?:irrelevante|\(|—|-\s)", unit, 1)[0].strip() if unit else ""
        lines.append({"name": _fold(m.group(1)), "code": _fold_code(_clean_line(m.group(2))), "unit": unit, "irrelevant": irr})
    return {"kind": "formal", "lines": lines, "bad": bad, "pedido": p.group(1).strip() if p else ""}


def _dims(node, env, issues):
    """Infer dims of an expression. env: name -> dims or None. Appends issue strings. Returns dims or None (unknown)."""
    if isinstance(node, ast.Constant): return {}
    if isinstance(node, ast.Name): return env.get(node.id)
    if isinstance(node, ast.UnaryOp): return _dims(node.operand, env, issues)
    if isinstance(node, ast.BinOp):
        l, r = _dims(node.left, env, issues), _dims(node.right, env, issues)
        if l is None or r is None: return None
        if isinstance(node.op, (ast.Add, ast.Sub, ast.Mod)):
            if l != r: issues.append("soma/subtração de %s com %s" % (U.show(l), U.show(r)))
            return l
        if isinstance(node.op, ast.Mult):
            for a, b in ((l, r), (r, l)):   # x*100 turns a fraction into %
                if isinstance(node.right if a is l else node.left, ast.Constant) and _lit(node.right if a is l else node.left) == 100 and "PCT" not in a and not b:
                    return U.mul(a, {"PCT": 1})
            return U.mul(l, r)
        if isinstance(node.op, (ast.Div, ast.FloorDiv)):
            if isinstance(node.right, ast.Constant) and _lit(node.right) == 100 and l.get("PCT") == 1:   # taxa/100
                return U.mul(l, {"PCT": 1}, -1)
            return U.mul(l, r, -1)
        if isinstance(node.op, ast.Pow):
            if isinstance(node.right, ast.Constant) and _lit(node.right) is not None and _lit(node.right).denominator == 1:
                return U.power(l, int(_lit(node.right)))
            if l: issues.append("potência de grandeza com dimensão %s e expoente não constante" % U.show(l))
            return {}
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        ds = [_dims(a, env, issues) for a in node.args]
        if any(d is None for d in ds): return None
        if node.func.id in ("min", "max") and any(d != ds[0] for d in ds): issues.append("%s() com dimensões diferentes" % node.func.id)
        if node.func.id == "round": return ds[0] if ds else {}
        return ds[0] if ds else {}
    return None


def _lit(node):
    try: return Fraction(str(node.value)) if isinstance(node.value, (int, float)) and not isinstance(node.value, bool) else None
    except (ValueError, ZeroDivisionError): return None


def check(question, text, tools=None):
    """Returns dict(kind, value (Fraction|None), checks={name: [issues]}, passed: bool, missing)."""
    f = extract(text)
    res = {"kind": f["kind"], "value": None, "checks": {}, "passed": False, "missing": f.get("missing", ""), "pedido": f.get("pedido", "")}
    if f["kind"] != "formal": return res
    ck = {k: [] for k in ("parse", "eval", "grounded", "constants", "used", "units", "asked", "sign")}
    ck["parse"] += ["linha não reconhecida: %s" % b for b in f["bad"]]
    lines = f["lines"]
    names = [l["name"] for l in lines]
    if not lines: ck["parse"].append("bloco vazio")
    ans = next((n for n in reversed(names) if n.lower() in ("resposta", "answer")), names[-1] if names else None)
    qn = question_numbers(question)
    trees, env, givens, used_tools = {}, {}, [], []
    for l in lines:
        try: trees[l["name"]] = ast.parse(l["code"], mode="eval").body
        except SyntaxError: ck["parse"].append("sintaxe: %s = %s" % (l["name"], l["code"][:60])); continue
    orig = {}
    for l in lines:
        node = trees.get(l["name"])
        if node is None: continue
        if tools and isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in tools.TOOLS: orig[l["name"]] = node
        declared = U.parse(l["unit"]) if l["unit"] else None
        if l["unit"] and declared is None: ck["units"].append("unidade desconhecida: %s (%s)" % (l["unit"][:20], l["name"]))
        if tools and isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in tools.TOOLS:
            env[l["name"]] = _tool_line(l, node, lines, trees, env, declared, ck, tools)
            used_tools.append(node.func.id)
            continue
        is_given = isinstance(node, ast.Constant) or (isinstance(node, ast.UnaryOp) and isinstance(node.operand, ast.Constant))
        if is_given:
            v = _lit(node if isinstance(node, ast.Constant) else node.operand)
            givens.append(l)
            if v is None or not _grounded(v, qn, formula=False): ck["grounded"].append("%s = %s não está no enunciado" % (l["name"], l["code"][:20]))
            env[l["name"]] = declared if declared is not None else ({} if not l["unit"] else None)
            if not l["unit"]: env[l["name"]] = None; ck["units"].append("dado sem unidade: %s" % l["name"])
            continue
        for sub in ast.walk(node):
            if isinstance(sub, ast.Constant):
                v = _lit(sub)
                if v is None or not _grounded(v, qn): ck["constants"].append("constante %s em %s não está no enunciado" % (sub.value, l["name"]))
        iss = []
        inferred = _dims(node, env, iss)
        ck["units"] += ["%s: %s" % (l["name"], i) for i in iss]
        if declared is not None and inferred is not None and declared != inferred:
            ck["units"].append("%s declarado %s mas calculado %s" % (l["name"], U.show(declared), U.show(inferred)))
        env[l["name"]] = inferred if inferred is not None else declared
    # used: transitive closure from the answer (tool lines keep their original argument names)
    trees = {**trees, **orig}
    if ans in trees:
        need, seen = [ans], set()
        while need:
            n = need.pop()
            if n in seen or n not in trees: continue
            seen.add(n); need += [s.id for s in ast.walk(trees[n]) if isinstance(s, ast.Name)]
        for g in givens:
            if g["name"] not in seen and not g["irrelevant"]: ck["used"].append("dado %s não é usado nem declarado irrelevante" % g["name"])
    au = asked_unit(question)
    if au and ans in env and env[ans] is not None:
        want = U.parse(au)
        got = env[ans]
        if want is not None and want != got and not (want == {"PCT": 1} and got == {}):
            ck["asked"].append("pedido em %s (%s), resposta tem %s" % (au, U.show(want), U.show(got)))
    src = "\n".join("%s = %s" % (l["name"], l["code"]) for l in lines if l["name"] in trees)
    if ans: src += "\nanswer = %s" % ans
    try: res["value"], _ = exactmath.evaluate(src)
    except exactmath.ExactError as e: ck["eval"].append(str(e)[:120])
    if res["value"] is not None and ans in env and env[ans] and set(env[ans]) <= {"L", "M", "T"} and all(e > 0 for e in env[ans].values()) \
            and res["value"] <= 0:
        ck["sign"].append("%s (%s) tem de ser positivo, deu %s" % (ans, U.show(env[ans]), exactmath.to_text(res["value"])))
    res["checks"] = {k: v for k, v in ck.items()}
    res["passed"] = not any(ck.values())
    res["asked_unit"] = au
    res["tools"] = used_tools
    return res


def _tool_line(l, node, lines, trees, env, declared, ck, tools):
    """Evaluate a tool call deterministically; rewrite the line as an exact literal. Returns the result dims."""
    fn, argdims, outdims = tools.TOOLS[node.func.id]
    if node.keywords or len(node.args) != len(argdims):
        ck["parse"].append("%s: %s espera %d argumentos" % (l["name"], node.func.id, len(argdims))); l["code"] = "0"; return None
    prior = []
    for p in lines:
        if p is l: break
        if p["name"] in trees: prior.append("%s = %s" % (p["name"], p["code"]))
    vals, ds = [], []
    for a, want in zip(node.args, argdims):
        d = _dims(a, env, [])
        ds.append(d)
        if want is not None and d is not None and d != want:
            ck["units"].append("%s: argumento de %s com %s, esperado %s" % (l["name"], node.func.id, U.show(d), U.show(want)))
        try: vals.append(exactmath.evaluate("\n".join(prior + ["answer = " + ast.unparse(a)]))[0])
        except exactmath.ExactError as e: ck["eval"].append("%s: %s" % (l["name"], str(e)[:80])); l["code"] = "0"; return None
    try: v = Fraction(fn(*vals))
    except Exception as e: ck["eval"].append("%s: %s falhou (%s)" % (l["name"], node.func.id, str(e)[:60])); l["code"] = "0"; return None
    l["code"] = "(%d/%d)" % (v.numerator, v.denominator)
    trees[l["name"]] = ast.parse(l["code"], mode="eval").body
    out = outdims(ds) if callable(outdims) and None not in ds else (None if callable(outdims) else outdims)
    if declared is not None and out is not None and declared != out:
        ck["units"].append("%s declarado %s mas %s devolve %s" % (l["name"], U.show(declared), node.func.id, U.show(out)))
    return out if out is not None else declared


def failures(res):
    return [i for k in ("parse", "eval", "grounded", "constants", "used", "units", "asked", "sign") for i in res["checks"].get(k, [])]
