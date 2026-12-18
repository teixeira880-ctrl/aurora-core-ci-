"""One vocabulary for results and evidence, shared by omega_pipeline, orchestrator and the engines. Stdlib only, pure.

RESULT classes (per EXECUTION; omega_pipeline and /v1/aurora/run use the same words):
  authorised   verified AND the capability is VALIDATED/COMMERCIAL AND, above "measurement" risk, a professional review is
               recorded. The only class with downstream_allowed = True.
  exploratory  computed by a deterministic engine and checked, but not authorised (today: every result)
  unverified   computed from inputs that could not be checked (e.g. LLM-chosen roles) - never for downstream use
  abstained    nothing computed: data missing, ambiguous or invalid; a clarification says what is needed
  refused      not run: permission, quota, unknown capability, unavailable engine, non-authorised upstream, engine error
  informative  text answers (chat, vision, document reading): not a calculation

VALUE classes (per VALUE; strongest first). A calculated value carries the WEAKEST class of the inputs it used:
  observed               read from a source the caller identifies (plan, document, site measurement given by the user)
  manufacturer_declared  product datasheet values, with a reference
  professional_declared  a named professional's figure (rule of thumb, practice), with provenance
  estimated              an estimate, labelled as such
  inferred               derived by a model or by reasoning, not measured
  unverified             no provenance
Never in this vocabulary: "validated" for a value - validation is a property of a capability/contract (catalogue), and
"needs professional approval" is the risk gate, reported separately (professional_review_required).
"""
RESULT_CLASSES = ("authorised", "exploratory", "unverified", "abstained", "refused", "informative")
VALUE_CLASSES = ("observed", "manufacturer_declared", "professional_declared", "estimated", "inferred", "unverified")
SOURCE_KINDS = {"plan": "observed", "document": "observed", "site_measurement": "observed", "user_measurement": "observed",
                "manufacturer_datasheet": "manufacturer_declared", "professional": "professional_declared",
                "user_estimate": "estimated", "model": "inferred"}


def value_class(source):
    """{"kind": ..., "reference": ...} -> value class; anything without a known kind AND a reference is 'unverified'."""
    if not isinstance(source, dict) or not str(source.get("reference") or "").strip(): return "unverified"
    return SOURCE_KINDS.get(source.get("kind"), "unverified")


def weakest(classes):
    cs = list(classes)
    if not cs or any(c not in VALUE_CLASSES for c in cs): return "unverified"
    return max(cs, key=VALUE_CLASSES.index)


def calculated(value, basis_classes, formula):
    """A computed value with its provenance class."""
    return {"value": value, "kind": "calculated", "basis": weakest(basis_classes), "formula": formula}


def downstream_allowed(result_class):
    return result_class == "authorised"
