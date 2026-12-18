"""Professional contributions (e.g. from the Construction Lab owner) turned into STRUCTURED, TESTABLE artefacts.
EXPERIMENTAL, stdlib only. Individual experience is never turned into a universal rule or a norm: every artefact keeps
the contributor, the declared scope and "basis": "individual_experience" (or "company_practice"), and starts unreviewed.

contribution = {"id", "type", "contributor": {"name", "role", "qualification"?}, "date", "basis": individual_experience |
                company_practice, "scope": {specialty?, work?, material?, country?, ...}, "body": {...type-specific...},
                "agreement"?: {"reference", "version", "signed_date"}}
agreement (Phase IV): reference to a SIGNED contribution agreement (template: docs/construction-360/contributions/ACORDO_
CONTRIBUICAO_PROPOSTA.md, pending legal review). Without it a contribution can be stored and tested but never promoted
past "unreviewed" (knowledge_store.review refuses approvals) and never marked usable in production. Existing contributions
are NOT assumed to be covered.
types -> artefact
  measurement_rule  {methodology, rule {mode, threshold_m2?, comparison?, basis?, deduct?}, context}
                    -> measurement profile (measurement_rules.validate_profile); usable only by naming its context
  real_case         {authorisation {by, reference, date}, anonymised: true, input, capability, expected, validated_by}
                    -> benchmark case origin "real" (refused without authorisation, anonymisation and a named validator
                       who is not the contributor)
  frequent_error    {capability, input, expected_reason, explanation}
                    -> benchmark case type "input_error" that the engine must abstain on (origin "professional")
  pathology | procedure | execution_method | experience
                    {concept, description, conditions?, limitations?, domain, node?}
                    -> knowledge entry, knowledge_class "practice" (experience) or "professional" (method/procedure),
                       validation_state "unreviewed", binding false
  result_validation {execution_id, decision approve|reject, note}
                    -> a review record for one engine execution (it does not authorise anything by itself)
"""
import re

import evidence
import knowledge
import measurement_rules as mr

TYPES = ("measurement_rule", "real_case", "frequent_error", "pathology", "procedure", "execution_method", "experience", "result_validation")
BASES = ("individual_experience", "company_practice")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SLUG = re.compile(r"[^a-z0-9_]+")


class ContributionError(ValueError):
    pass


def _need(d, keys, f):
    for k_ in keys:
        if d.get(k_) in (None, "", [], {}): raise ContributionError("%s.%s required" % (f, k_))


def check(c):
    if not isinstance(c, dict): raise ContributionError("contribution must be an object")
    _need(c, ("id", "type", "contributor", "date", "basis", "scope", "body"), "contribution")
    if c["type"] not in TYPES: raise ContributionError("type: one of %s" % ", ".join(TYPES))
    if c["basis"] not in BASES: raise ContributionError("basis: individual_experience | company_practice (a contribution is never a norm)")
    if not DATE.match(str(c["date"])): raise ContributionError("date YYYY-MM-DD")
    _need(c["contributor"], ("name", "role"), "contributor")
    if not isinstance(c["scope"], dict) or any(k_ not in mr.SCOPE_KEYS for k_ in c["scope"]): raise ContributionError("scope keys among %s" % list(mr.SCOPE_KEYS))
    if c.get("agreement") is not None:
        a = c["agreement"]
        if not isinstance(a, dict): raise ContributionError("agreement must be an object")
        _need(a, ("reference", "version", "signed_date"), "agreement")
        if not DATE.match(str(a["signed_date"])): raise ContributionError("agreement.signed_date YYYY-MM-DD")


def _source(c):
    return {"kind": "professional", "reference": "contribution %s by %s (%s), %s, %s" % (c["id"], c["contributor"]["name"], c["contributor"]["role"], c["date"], c["basis"])}


def convert(c):
    """-> {"kind": profile|benchmark_case|knowledge_entry|review_record, "artefact": ..., "provenance": ...}"""
    check(c)
    b, t = c["body"], c["type"]
    prov = {"contribution": c["id"], "contributor": c["contributor"], "basis": c["basis"], "scope": c["scope"], "date": c["date"],
            "universal": False, "validation_state": "unreviewed", "agreement": c.get("agreement"),
            "production_use": "allowed only after agreement + legal review + expert review" if c.get("agreement") else "blocked: no recorded contribution agreement"}
    if t == "measurement_rule":
        _need(b, ("methodology", "rule"), "body")
        scope = dict(c["scope"], methodology=str(b["methodology"]))
        p = {"id": "prof.%s" % SLUG.sub("_", c["id"].lower()), "scope": scope, "rule": b["rule"], "source": _source(c), "validation_state": "unreviewed"}
        try: mr.validate_profile(p)
        except mr.Abstain as e: raise ContributionError("measurement rule: %s" % e.message)
        return {"kind": "measurement_profile", "artefact": p, "provenance": prov,
                "use": "only when a request's context names methodology %r (never applied by default)" % scope["methodology"]}
    if t == "real_case":
        _need(b, ("authorisation", "capability", "input", "expected", "validated_by"), "body")
        _need(b["authorisation"], ("by", "reference", "date"), "body.authorisation")
        if b.get("anonymised") is not True: raise ContributionError("body.anonymised must be true (no client, address or personal data)")
        if b["validated_by"] == c["contributor"]["name"]: raise ContributionError("body.validated_by must be a different professional from the contributor")
        case = {"id": "R-%s" % SLUG.sub("_", c["id"]).upper(), "type": "real_case", "origin": "real", "capability": b["capability"], "input": b["input"],
                "expected": b["expected"], "derivation": "real case contributed by %s; expected values validated by %s" % (c["contributor"]["name"], b["validated_by"]),
                "authorisation": b["authorisation"], "anonymised": True}
        return {"kind": "benchmark_case", "artefact": case, "provenance": prov}
    if t == "frequent_error":
        _need(b, ("capability", "input", "expected_reason", "explanation"), "body")
        case = {"id": "E-%s" % SLUG.sub("_", c["id"]).upper(), "type": "input_error", "origin": "professional", "capability": b["capability"], "input": b["input"],
                "expected": {"result_class": "abstained", "reason": b["expected_reason"]}, "derivation": "frequent error reported by %s: %s" % (c["contributor"]["name"], b["explanation"])}
        return {"kind": "benchmark_case", "artefact": case, "provenance": prov}
    if t == "result_validation":
        _need(b, ("execution_id", "decision"), "body")
        if b["decision"] not in ("approve", "reject"): raise ContributionError("body.decision approve | reject")
        return {"kind": "review_record", "artefact": {"execution_id": b["execution_id"], "reviewer": c["contributor"], "decision": b["decision"], "note": b.get("note"),
                                                      "effect": "recorded only; authorisation of a result follows omega_pipeline rules"}, "provenance": prov}
    _need(b, ("concept", "description", "domain"), "body")
    e = {"id": "kn.%s.contrib_%s" % (b["domain"], SLUG.sub("_", c["id"].lower())), "knowledge_class": "practice" if t == "experience" else "professional",
         "domain": b["domain"], "node": b.get("node"), "concept": str(b["concept"])[:200], "definition": str(b["description"])[:4000],
         "methodology": t, "variables": b.get("variables", []), "conditions": b.get("conditions", []),
         "limitations": list(b.get("limitations", [])) + ["individual professional contribution: not a norm, not universal (scope %s)" % c["scope"]],
         "source": {"authority": "professional", "reference": _source(c)["reference"], "text_reproduced": False}, "contributor": {"id": c["contributor"]["name"], "role": c["contributor"]["role"]},
         "jurisdiction": c["scope"].get("country", "unspecified"), "language": b.get("language", "pt"), "date": c["date"], "version": "1",
         "licence": ("contribution agreement %s v%s signed %s" % (c["agreement"]["reference"], c["agreement"]["version"], c["agreement"]["signed_date"]) if c.get("agreement")
                     else "contribution to Aurora by %s: NO recorded agreement (not usable in production)" % c["contributor"]["name"]),
         "contribution_agreement": c.get("agreement"), "validation_state": "unreviewed",
         "relations": [], "binding": False}
    try: knowledge.validate(e)
    except knowledge.KnowledgeError as ex: raise ContributionError("knowledge entry: %s" % ex)
    return {"kind": "knowledge_entry", "artefact": e, "provenance": prov}


def run_frequent_error(art, runner):
    """Executes a converted frequent_error case with runner(capability, input) -> pipeline result; True if the engine
    abstained with the expected reason (the error is caught)."""
    r = runner(art["capability"], art["input"])
    got = (r.get("clarification") or r.get("error") or {}).get("reason")
    return r.get("result_class") == "abstained" and got == art["expected"]["reason"], got
