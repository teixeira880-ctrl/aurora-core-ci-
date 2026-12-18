"""Ingestion of AUTHORISED sources into the knowledge system (knowledge.py). EXPERIMENTAL, stdlib only, no network.

1. register_source(content: bytes, meta) -> source record. The file is identified by its sha256; the caller DECLARES the
   licence: {"name", "storage": bool, "excerpts": bool, "evidence"?}. No licence -> refused. Standards (authority
   standard_body) are METADATA ONLY by default (storage and excerpts forced off); only a declared licence evidence
   {reference, holder, scope} (e.g. the organisation's subscription contract) lets a standard's text be stored in the
   PRIVATE store (knowledge_store.py) - knowledge entries still never reproduce it (text_reproduced false).
2. draft_entry(source, fields, page, extracted_by, excerpt=None) -> a knowledge entry in state "unreviewed", binding false,
   validated by knowledge.validate. extracted_by "model" marks every value "inferred" until a person checks the page;
   "human" marks it as read by the named person. Promotion (single_source -> expert_reviewed, binding) is a separate
   human step with reviewers (knowledge.py rules); nothing here promotes an entry.
Catalogued knowledge is not knowledge learned by a model: entries are data consulted with their source.
"""
import hashlib, re

import knowledge

CLASS_BY_AUTHORITY = {"manufacturer": "manufacturer", "legislation": "regulatory", "standard_body": "regulatory",
                      "peer_reviewed": "scientific", "professional": "professional"}
EXCERPT_MAX = 500
SLUG = re.compile(r"[^a-z0-9_]+")
# provenance comes from the registered source only: fields cannot override it
PROTECTED = ("binding", "validation_state", "knowledge_class", "source", "licence", "jurisdiction", "version", "date", "language")


class IngestError(ValueError):
    pass


def register_source(content, meta):
    if not isinstance(content, (bytes, bytearray)) or not content: raise IngestError("content: the source file bytes")
    if not isinstance(meta, dict): raise IngestError("meta must be an object")
    auth = meta.get("authority")
    if auth not in CLASS_BY_AUTHORITY: raise IngestError("authority must be one of %s" % sorted(CLASS_BY_AUTHORITY))
    lic = meta.get("licence")
    if not isinstance(lic, dict) or not str(lic.get("name") or "").strip() or not isinstance(lic.get("storage"), bool) or not isinstance(lic.get("excerpts"), bool):
        raise IngestError("licence {name, storage: bool, excerpts: bool} must be declared: unknown licence -> not ingested")
    for k in ("title", "reference", "jurisdiction", "language", "version", "date"):
        if not str(meta.get(k) or "").strip(): raise IngestError("meta.%s required" % k)
    if not knowledge.DATE.match(str(meta["date"])): raise IngestError("meta.date YYYY-MM-DD")
    std = auth == "standard_body"
    ev = lic.get("evidence")             # licensed standards: who holds which licence (document reference), declared by a person
    has_ev = isinstance(ev, dict) and all(str(ev.get(x) or "").strip() for x in ("reference", "holder", "scope"))
    return {"id": "src." + SLUG.sub("_", str(meta["title"]).lower())[:50].strip("_"), "sha256": hashlib.sha256(bytes(content)).hexdigest(),
            "bytes": len(content), "authority": auth, "title": str(meta["title"])[:200], "reference": str(meta["reference"])[:300],
            "publisher": str(meta.get("publisher") or "")[:120], "jurisdiction": str(meta["jurisdiction"]), "language": str(meta["language"]),
            "version": str(meta["version"]), "date": str(meta["date"]), "valid_from": meta.get("valid_from"),
            "licence": {"name": str(lic["name"])[:80], "storage": bool(lic["storage"]) and (not std or has_ev),
                        "excerpts": bool(lic["excerpts"]) and (not std or has_ev),
                        "evidence": {x: str(ev[x])[:200] for x in ("reference", "holder", "scope")} if has_ev else None},
            "text_reproduced": False}


def draft_entry(source, fields, page, extracted_by, excerpt=None, extractor=None):
    """fields: id, domain, node, concept, definition, methodology, variables, conditions, limitations, relations? ..."""
    if extracted_by not in ("human", "model"): raise IngestError("extracted_by: human or model")
    if extracted_by == "human" and not str(extractor or "").strip(): raise IngestError("extractor: who read the page")
    if page is None or not str(page).strip(): raise IngestError("page (or section) of the source is required")
    bad = sorted(k for k in fields if k in PROTECTED)
    if bad: raise IngestError("fields cannot set provenance keys %s: they come from the registered source" % bad)
    if excerpt is not None:
        if (source.get("authority") == "standard_body" and not source["licence"].get("evidence")) or not source["licence"]["excerpts"]: raise IngestError("the declared licence does not allow excerpts (or the source is a standard)")
        if len(excerpt) > EXCERPT_MAX: raise IngestError("excerpt longer than %d characters" % EXCERPT_MAX)
    kc = CLASS_BY_AUTHORITY[source["authority"]]
    e = {"knowledge_class": kc, "jurisdiction": source["jurisdiction"], "language": source["language"], "date": source["date"],
         "version": source["version"], "licence": source["licence"]["name"], "validation_state": "unreviewed", "binding": False,
         "relations": [], "conditions": [], "limitations": []}
    e.update(fields)
    e["source"] = {"authority": source["authority"], "reference": "%s (%s), %s" % (source["title"], source["version"], source["reference"]),
                   "sha256": source["sha256"], "page": str(page), "extracted_by": extracted_by, "extractor": extractor,
                   "value_class": "inferred" if extracted_by == "model" else "observed",
                   "text_reproduced": False if excerpt is None else "excerpt", "excerpt": excerpt,
                   "valid_from": source.get("valid_from")}
    if kc == "professional": e.setdefault("contributor", fields.get("contributor"))
    knowledge.validate(e)
    return e
