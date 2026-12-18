"""Construction Knowledge System: versioned, structured entries with provenance (aurora_unified/knowledge/*.json).
Schema + validator + rules. Stdlib only. Content policy: no norm text, article numbers or material properties are
written from memory; standards are stored as METADATA only (text_reproduced must be false); every entry names its source.

Knowledge classes (never interchangeable):
  scientific    peer-reviewed / textbook science          regulatory   legislation or a standard (binding only here)
  manufacturer  datasheet / declaration of performance     professional a named professional's method or rule
  practice      field experience (one case is not proof)  estimated    an estimate, labelled
  unverified    no adequate source yet                     internal_method  how an Aurora engine computes (source = code + tests)

Rules enforced by validate():
  - only "regulatory" may be binding (binding: true); an opinion is never presented as an obligation
  - regulatory: jurisdiction, source authority legislation|standard_body, version, date, valid_from; standard_body sources
    must have text_reproduced false (copyright: metadata and references only)
  - professional / practice: contributor provenance; "expert_reviewed" needs >= 2 reviews by distinct reviewers who are
    not the contributor; a single testimony stays "unreviewed"/"single_source" and is never universal
  - every relation target exists; every variable has a unit (or "1" for dimensionless)
"""
import json, re
from pathlib import Path

import capability_catalog as cc

HERE = Path(__file__).resolve().parent
DIR = HERE / "knowledge"
CLASSES = ("scientific", "regulatory", "manufacturer", "professional", "practice", "estimated", "unverified", "internal_method")
AUTHORITIES = ("legislation", "standard_body", "peer_reviewed", "manufacturer", "professional", "internal_engine", "user", "none")
STATES = ("unreviewed", "single_source", "internal_tested", "expert_reviewed", "superseded", "rejected")
RELATIONS = ("uses", "part_of", "depends_on", "supersedes", "contradicts", "see_also", "implemented_by")
ID = re.compile(r"^kn\.[a-z0-9_]+(\.[a-z0-9_]+)+$")
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
REQUIRED = ("id", "knowledge_class", "domain", "node", "concept", "definition", "methodology", "variables", "conditions", "limitations",
            "source", "jurisdiction", "language", "date", "version", "licence", "validation_state", "relations", "binding")


class KnowledgeError(ValueError):
    pass


def validate(e, known_ids=None):
    errs = []
    for k in REQUIRED:
        if k not in e: errs.append("missing " + k)
    if errs: raise KnowledgeError("%s: %s" % (e.get("id", "?"), "; ".join(errs)))
    nodes = cc.taxonomy_nodes()
    if not ID.match(e["id"]): errs.append("id must look like kn.<domain>.<name>")
    if e["knowledge_class"] not in CLASSES: errs.append("knowledge_class %r" % e["knowledge_class"])
    if e["domain"] not in nodes or nodes[e["domain"]]["domain"] != e["domain"]: errs.append("domain %r is not a taxonomy domain" % e["domain"])
    if e["node"] is not None and (e["node"] not in nodes or nodes[e["node"]]["domain"] != e["domain"]): errs.append("node %r not in domain %s" % (e["node"], e["domain"]))
    if e["validation_state"] not in STATES: errs.append("validation_state %r" % e["validation_state"])
    if not DATE.match(str(e["date"])): errs.append("date must be YYYY-MM-DD")
    src = e["source"] if isinstance(e["source"], dict) else {}
    if src.get("authority") not in AUTHORITIES or not str(src.get("reference") or "").strip(): errs.append("source needs authority and reference")
    for v in e["variables"]:
        if not (isinstance(v, dict) and v.get("symbol") and v.get("unit")): errs.append("every variable needs symbol and unit ('1' if dimensionless)")
    if e["binding"] is not False and e["knowledge_class"] != "regulatory": errs.append("only regulatory knowledge may be binding")
    if e["knowledge_class"] == "regulatory":
        if src.get("authority") not in ("legislation", "standard_body"): errs.append("regulatory knowledge needs a legislation or standard_body source")
        for k in ("version", "valid_from"):
            if not str(e.get(k) or src.get(k) or "").strip(): errs.append("regulatory knowledge needs %s" % k)
        if not str(e["jurisdiction"] or "").strip() or e["jurisdiction"] == "none": errs.append("regulatory knowledge needs a jurisdiction")
        if src.get("authority") == "standard_body" and src.get("text_reproduced") is not False: errs.append("standards: metadata only (text_reproduced false)")
    if e["knowledge_class"] in ("professional", "practice"):
        c = e.get("contributor") or {}
        if not (c.get("id") and c.get("role")): errs.append("professional/practice knowledge needs contributor {id, role}")
        revs = e.get("reviews") or []
        distinct = {r.get("reviewer") for r in revs if r.get("reviewer") and r.get("reviewer") != c.get("id") and r.get("verdict") == "agree"}
        if e["validation_state"] == "expert_reviewed" and len(distinct) < 2: errs.append("expert_reviewed needs >= 2 agreeing reviewers other than the contributor")
        if e.get("universal") is True and e["validation_state"] != "expert_reviewed": errs.append("a single testimony cannot be stated as universal")
    if e["knowledge_class"] == "internal_method" and src.get("authority") != "internal_engine": errs.append("internal_method must cite the engine (authority internal_engine)")
    for r in e["relations"]:
        if not isinstance(r, dict) or r.get("type") not in RELATIONS: errs.append("relation type must be one of %s" % (RELATIONS,))
        elif known_ids is not None and r.get("target") not in known_ids and not str(r.get("target", "")).startswith(("aurora_unified/", "construction.")):
            errs.append("relation target %r unknown" % r.get("target"))
    if errs: raise KnowledgeError("%s: %s" % (e["id"], "; ".join(errs)))
    return e


def load(directory=DIR):
    entries = []
    for p in sorted(Path(directory).glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        entries += d["entries"]
    ids = [e.get("id") for e in entries]
    if len(ids) != len(set(ids)): raise KnowledgeError("duplicate knowledge ids")
    for e in entries: validate(e, set(ids))
    return {e["id"]: e for e in entries}


def query(entries, domain=None, node=None, knowledge_class=None, binding=None):
    """Filtered view; every row keeps its class and validation state, so an answer can never drop the label."""
    out = []
    for e in entries.values():
        if domain and e["domain"] != domain: continue
        if node and e["node"] != node: continue
        if knowledge_class and e["knowledge_class"] != knowledge_class: continue
        if binding is not None and e["binding"] is not binding: continue
        out.append({k: e[k] for k in ("id", "knowledge_class", "concept", "validation_state", "binding", "jurisdiction", "source")})
    return sorted(out, key=lambda r: r["id"])
