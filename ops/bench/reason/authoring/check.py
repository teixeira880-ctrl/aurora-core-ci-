import json, sys, collections, re
from fractions import Fraction
path = sys.argv[1]
items = [json.loads(l) for l in open(path, encoding="utf-8") if l.strip()]
errs = []
dom = collections.Counter(i["domain"] for i in items)
st = collections.Counter(i["structure"] for i in items)
unans = collections.Counter(i["domain"] for i in items if not i["answerable"])
ids = [i["id"] for i in items]
if ids != ["rh-%03d" % k for k in range(1, 73)]: errs.append("ids")
if len(items) != 72: errs.append("count %d" % len(items))
for d in ["math", "engineering", "finance", "logic", "programming", "interpretation"]:
    if dom[d] != 12: errs.append("domain %s=%d" % (d, dom[d]))
for d in ["math", "engineering", "finance", "interpretation"]:
    if unans[d] != 2: errs.append("unanswerable %s=%d" % (d, unans[d]))
for d in ["logic", "programming"]:
    if unans[d]: errs.append("unanswerable in %s" % d)
if max(st.values()) > 2: errs.append("structure >2")
ALLOWED = {"fractions", "math"}
CODE_ALLOWED = {"datetime"}
solve_ok = 0; tests_total = 0; tests_ok = 0
for it in items:
    exp_type = {"logic": "choice", "programming": "code"}.get(it["domain"], "number")
    if it["answer_type"] != exp_type: errs.append(it["id"] + " answer_type")
    src = it["solution"]
    for m in re.findall(r"^\s*(?:from|import)\s+(\w+)", src, re.M):
        if m not in ALLOWED and not (it["answer_type"] == "code" and m in CODE_ALLOWED): errs.append(it["id"] + " import " + m)
    ns = {}
    try:
        exec(src, ns)
    except Exception as e:
        errs.append("%s exec %r" % (it["id"], e)); continue
    if it["answer_type"] == "code":
        fn = it.get("function_name")
        if not fn or "ref" not in ns or "TESTS" not in ns: errs.append(it["id"] + " code fields"); continue
        if len(ns["TESTS"]) < 6: errs.append(it["id"] + " <6 tests")
        ns[fn] = ns["ref"]
        for t in ns["TESTS"]:
            tests_total += 1
            if fn not in t: errs.append(it["id"] + " test w/o name")
            try:
                exec(t, ns); tests_ok += 1
            except Exception as e:
                errs.append("%s test fail %s %r" % (it["id"], t, e))
        continue
    try:
        r1 = ns["solve"](); r2 = ns["solve"]()
    except Exception as e:
        errs.append("%s solve %r" % (it["id"], e)); continue
    if r1 != r2: errs.append(it["id"] + " nondeterministic")
    if not it["answerable"]:
        if r1 != "SEM_DADOS": errs.append(it["id"] + " expected SEM_DADOS")
    elif it["answer_type"] == "choice":
        if r1 not in ("A", "B", "C", "D"): errs.append(it["id"] + " bad letter")
        if not all(("%s)" % L) in it["question"] for L in "ABCD"): errs.append(it["id"] + " options missing")
    else:
        if isinstance(r1, bool) or not isinstance(r1, (int, Fraction)): errs.append(it["id"] + " bad number type %r" % type(r1))
    solve_ok += 1
print("items", len(items), dict(dom))
print("unanswerable", dict(unans))
print("solve_ok", solve_ok, "/", sum(1 for i in items if i["answer_type"] != "code"))
print("tests", tests_ok, "/", tests_total)
print("structure_max", max(st.values()), "distinct", len(st))
if errs:
    print("ERRORS:"); [print(" ", e) for e in errs]; sys.exit(1)
print("ALL OK")
