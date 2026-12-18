"""Opening-deduction rules for measured surfaces: CONFIGURABLE, never universal. EXPERIMENTAL, stdlib only, exact Fractions.

No rule, threshold, norm name or methodology is built in. A rule reaches an engine in one of three ways, all explicit:
  1. inline:   {"mode": "none"} | {"mode": "full"} |
               {"mode": "threshold", "threshold_m2": "<number>", "comparison": "gt"|"ge",
                "basis": "per_opening"|"total", "deduct": "whole"|"excess"}            (every field required)
  2. profile:  {"profile": "<id>"}         resolved among the profiles supplied with the request
  3. context:  {"context": {specialty, work, material, contract, country, methodology, norm, manufacturer}}
               a profile matches when every key of its scope equals the context; methodology is REQUIRED in the
               context (otherwise: ask); zero matches -> ask; several -> ask, listing them.
Each form may carry "source" {kind, reference} (contract clause, measurement method document, manufacturer instruction):
its evidence class enters the deducted quantity (no source -> unverified).

Semantics (unit area a = width x height of ONE opening, n = count; T = threshold):
  per_opening  an opening qualifies when a > T (gt) or a >= T (ge);   whole: deduct a*n   excess: deduct (a - T)*n
  total        S = sum of a*n over all openings; qualifies when S > T / S >= T;  whole: deduct S   excess: deduct S - T
Profiles are data supplied by the caller or a reviewed library; this repository ships NONE (test fixtures only).
"""
from decimal import Decimal, localcontext
from fractions import Fraction as F

import construction_math as cm
import evidence

Abstain = cm.Abstain
MODES = ("none", "full", "threshold")
COMPARISONS = ("gt", "ge")
BASES = ("per_opening", "total")
DEDUCTS = ("whole", "excess")
SCOPE_KEYS = ("specialty", "work", "material", "contract", "country", "methodology", "norm", "manufacturer")
VERSION = "0.1.0"


def _rule(r, f):
    if not isinstance(r, dict) or r.get("mode") not in MODES:
        raise Abstain("missing_deduction_rule", "%s.mode: none, full or threshold (no default methodology)" % f, f)
    if r["mode"] != "threshold": return {"mode": r["mode"]}
    out = {"mode": "threshold"}
    for k, allowed in (("comparison", COMPARISONS), ("basis", BASES), ("deduct", DEDUCTS)):
        if r.get(k) not in allowed:
            raise Abstain("incomplete_deduction_rule", "%s.%s: one of %s - inclusive/exclusive limit, per opening or sum, whole or excess are never assumed" % (f, k, list(allowed)), f)
        out[k] = r[k]
    if "threshold_m2" not in r: raise Abstain("incomplete_deduction_rule", "%s.threshold_m2 is required" % f, f)
    t = F(cm._number(r["threshold_m2"], f + ".threshold_m2"))
    if not F(0) <= t <= 1000: raise Abstain("out_of_bounds", "%s.threshold_m2 outside [0, 1000]" % f, f)
    out["threshold_m2"] = t
    return out


def validate_profile(p, f="profile"):
    if not isinstance(p, dict) or not str(p.get("id") or "").strip(): raise Abstain("invalid_profile", f + ": id required", f)
    scope = p.get("scope")
    if not isinstance(scope, dict) or not scope or any(k not in SCOPE_KEYS for k in scope):
        raise Abstain("invalid_profile", "%s.scope: non-empty, keys among %s" % (f, list(SCOPE_KEYS)), f)
    if "methodology" not in scope: raise Abstain("invalid_profile", f + ".scope.methodology is required", f)
    if evidence.value_class(p.get("source")) == "unverified":
        raise Abstain("invalid_profile", f + ".source {kind, reference}: a profile without provenance is refused", f)
    return {"id": str(p["id"])[:60], "scope": {k: str(v) for k, v in scope.items()}, "rule": _rule(p.get("rule"), f + ".rule"),
            "source": p["source"], "validation_state": str(p.get("validation_state") or "unreviewed")}


def resolve(spec, profiles=None, f="deduction_rule"):
    """-> {"rule": normalised rule, "how": inline|profile|context, "profile_id": ..., "evidence_class": ...}"""
    if spec in ("none", "full"): spec = {"mode": spec}                 # unambiguous shorthands
    if not isinstance(spec, dict):
        raise Abstain("missing_deduction_rule", "%s: the surface has openings: give a rule, a profile or a context with a methodology (no default)" % f, f)
    plist = [validate_profile(p, "measurement_profiles[%d]" % i) for i, p in enumerate(profiles or [])]
    ids = [p["id"] for p in plist]
    if len(ids) != len(set(ids)): raise Abstain("invalid_profile", "duplicate measurement profile ids", "measurement_profiles")
    if "mode" in spec:
        return {"rule": _rule(spec, f), "how": "inline", "profile_id": None, "evidence_class": evidence.value_class(spec.get("source"))}
    if "profile" in spec:
        hit = [p for p in plist if p["id"] == spec["profile"]]
        if not hit: raise Abstain("unknown_profile", "%s.profile %r is not among the supplied measurement_profiles" % (f, str(spec["profile"])[:60]), f)
        return {"rule": hit[0]["rule"], "how": "profile", "profile_id": hit[0]["id"], "evidence_class": evidence.value_class(hit[0]["source"])}
    ctx = spec.get("context")
    if not isinstance(ctx, dict) or not str(ctx.get("methodology") or "").strip():
        raise Abstain("missing_methodology", "%s.context.methodology: which measurement methodology applies (contract, method, norm)? not assumed" % f, f)
    ctx = {k: str(v) for k, v in ctx.items() if k in SCOPE_KEYS}
    hit = [p for p in plist if all(ctx.get(k) == v for k, v in p["scope"].items())]
    if not hit: raise Abstain("no_matching_profile", "no supplied measurement profile matches this context: give the rule or a profile", f)
    if len(hit) > 1: raise Abstain("ambiguous_profile", "several profiles match (%s): choose one" % ", ".join(p["id"] for p in hit), f)
    return {"rule": hit[0]["rule"], "how": "context", "profile_id": hit[0]["id"], "evidence_class": evidence.value_class(hit[0]["source"])}


def deduct(rule, openings):
    """openings: [{"id", "unit_area_m2": F, "count": int}] -> (deducted F, [per-opening decisions])"""
    m = rule["mode"]
    if m == "none": return F(0), [{"id": o["id"], "deducted_m2": F(0)} for o in openings]
    if m == "full": return sum((o["unit_area_m2"] * o["count"] for o in openings), F(0)), [{"id": o["id"], "deducted_m2": o["unit_area_m2"] * o["count"]} for o in openings]
    t, ge = rule["threshold_m2"], rule["comparison"] == "ge"
    passes = (lambda a: a >= t) if ge else (lambda a: a > t)
    if rule["basis"] == "per_opening":
        rows = []
        for o in openings:
            a = o["unit_area_m2"]
            d = F(0) if not passes(a) else (a if rule["deduct"] == "whole" else a - t) * o["count"]
            rows.append({"id": o["id"], "deducted_m2": d})
        return sum((r["deducted_m2"] for r in rows), F(0)), rows
    s = sum((o["unit_area_m2"] * o["count"] for o in openings), F(0))
    d = F(0) if not passes(s) else (s if rule["deduct"] == "whole" else s - t)
    return d, [{"id": "total", "sum_m2": s, "deducted_m2": d}]


def verify_deduct(rule_out, openings_out, deducted_str):
    """Independent recount in Decimal from PUBLISHED strings (rule as published, openings as published)."""
    with localcontext() as c:
        c.prec = 40
        m = rule_out["mode"]
        areas = [(Decimal(o["unit_area_m2"]), int(o["count"])) for o in openings_out]
        if m == "none": exp = Decimal(0)
        elif m == "full": exp = sum((a * n for a, n in areas), Decimal(0))
        else:
            t = Decimal(rule_out["threshold_m2"])
            ok = (lambda a: a >= t) if rule_out["comparison"] == "ge" else (lambda a: a > t)
            if rule_out["basis"] == "per_opening":
                exp = sum(((a if rule_out["deduct"] == "whole" else a - t) * n for a, n in areas if ok(a)), Decimal(0))
            else:
                s = sum((a * n for a, n in areas), Decimal(0))
                exp = Decimal(0) if not ok(s) else (s if rule_out["deduct"] == "whole" else s - t)
        return abs(exp - Decimal(deducted_str)) <= Decimal("0.000001")


def published(rule):
    return {k: (cm._out(v) if isinstance(v, F) else v) for k, v in rule.items()}
