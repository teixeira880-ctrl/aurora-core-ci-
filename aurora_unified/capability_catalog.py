"""Capability catalogue: one versioned CONTRACT per competence (aurora_unified/contracts/*.json), validated on load, with a
MATURITY that is computed, never declared. Not wired: /v1/capabilities (registry.py) is unchanged; nothing here runs at
request time. Standard library only.

Maturity ladder (each level requires the previous one):
  PLANNED       competence listed, no implementation that imports
  EXPERIMENTAL  implementation imports, validator imports, every test file exists
  VALIDATED     + a real-engine entry in the validation ledger for THIS contract_version
  COMMERCIAL    + wired to the API + every engine COMMERCIAL_APPROVED, or COMMERCIAL_CONDITIONAL WITH a documentary approval,
                + a documentary owner approval for the capability itself (approvals file). Unreachable today: 0 approvals.
A contract's own "status" is a CAP: PLANNED or EXPERIMENTAL stop the computed level there; VALIDATED declares that the
capability MAY go further, and it reaches COMMERCIAL only when every commercial gate above passes. "COMMERCIAL" may not be
written in a contract.
LEDGER GAP (today): VALIDATED needs a ledger entry with real_engine=true AND contract_version. registry.record() does not
write contract_version yet, so no contract can reach VALIDATED (let alone COMMERCIAL) until a real-engine runner records it.
An engine whose licence is BLOCKED, RESEARCH_ONLY or LEGAL_REVIEW_REQUIRED, or is unknown, makes the capability UNAVAILABLE.
"""
import importlib, json, re
from pathlib import Path

import aua_defs

HERE = Path(__file__).resolve().parent
CONTRACTS = HERE / "contracts"
REPO = HERE.parent
LEVELS = ("PLANNED", "EXPERIMENTAL", "VALIDATED", "COMMERCIAL")
DECLARABLE = ("PLANNED", "EXPERIMENTAL", "VALIDATED")
BAD_LICENCE = ("BLOCKED", "RESEARCH_ONLY", "LEGAL_REVIEW_REQUIRED")
SEMVER = re.compile(r"^\d+\.\d+\.\d+$")
CAP_ID = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")
REQUIRED = {"capability": str, "contract_version": str, "status": str, "label": str, "implementation": str, "wired": bool,
            "scopes": list, "engines": list, "deterministic": bool, "validator": str, "input": dict, "output": dict,
            "limitations": list, "tests": list, "licence": str, "family": str, "node": str, "risk_class": str}


class ContractError(ValueError):
    pass


def validate(c, name="contract"):
    """Structural check of one contract dict. Raises ContractError listing every problem."""
    errs = []
    if not isinstance(c, dict): raise ContractError("%s: not a JSON object" % name)
    for k, t in REQUIRED.items():
        if k not in c: errs.append("missing %s" % k)
        elif not isinstance(c[k], t): errs.append("%s must be %s" % (k, t.__name__))
    if errs: raise ContractError("%s: %s" % (name, "; ".join(errs)))
    if not CAP_ID.match(c["capability"]): errs.append("capability id %r is not dotted lower-case" % c["capability"])
    if not SEMVER.match(c["contract_version"]): errs.append("contract_version %r is not MAJOR.MINOR.PATCH" % c["contract_version"])
    if c["status"] not in DECLARABLE: errs.append("status %r: only %s may be declared (COMMERCIAL is computed)" % (c["status"], "/".join(DECLARABLE)))
    bad = [s for s in c["scopes"] if s not in aua_defs.SCOPES]
    if bad or not c["scopes"]: errs.append("scopes must be a non-empty subset of aua_defs.SCOPES (bad: %s)" % bad)
    if not all(isinstance(e, str) and e for e in c["engines"]): errs.append("engines must be catalogue ids (strings)")
    for k in ("implementation", "validator"):
        if not re.match(r"^aurora_unified/[\w/]+\.py:\w+$", c[k]): errs.append("%s must be 'aurora_unified/<module>.py:<function>'" % k)
    if not c["tests"] or not all(isinstance(t, str) for t in c["tests"]): errs.append("tests must list at least one test file")
    if c["wired"] and c["status"] == "PLANNED": errs.append("a PLANNED capability cannot be wired")
    if c["family"] not in aua_defs.FAMILIES: errs.append("family %r not in aua_defs.FAMILIES" % c["family"])
    if c["risk_class"] not in aua_defs.RISK_CLASSES: errs.append("risk_class %r not in aua_defs.RISK_CLASSES" % c["risk_class"])
    dom = taxonomy_nodes().get(c["node"])
    if dom is None: errs.append("node %r is not a taxonomy node (contracts/taxonomy.json)" % c["node"])
    elif aua_defs.RISK_CLASSES.index(c["risk_class"]) < aua_defs.RISK_CLASSES.index(dom["risk_class"]) if c["risk_class"] in aua_defs.RISK_CLASSES else False:
        errs.append("risk_class %s is lower than the domain default %s: a contract may only raise it" % (c["risk_class"], dom["risk_class"]))
    if "input_schema" in c:                     # optional machine-readable input schema (protocol v2); prose "input" stays
        import input_schema
        try: input_schema.check_schema(c["input_schema"])
        except (input_schema.SchemaError, TypeError) as e: errs.append("input_schema: %s" % e)
    if errs: raise ContractError("%s: %s" % (name, "; ".join(errs)))
    return c


_TAX = {}


def taxonomy(directory=CONTRACTS):
    """contracts/taxonomy.json, validated: unique ids, known families and risk classes."""
    t = json.loads((Path(directory) / "taxonomy.json").read_text(encoding="utf-8"))
    seen = set()
    for d in t["domains"]:
        if d["family"] not in aua_defs.FAMILIES: raise ContractError("taxonomy %s: family %r" % (d["id"], d["family"]))
        if d["risk_class"] not in aua_defs.RISK_CLASSES: raise ContractError("taxonomy %s: risk_class %r" % (d["id"], d["risk_class"]))
        for n in [d] + d["nodes"]:
            if n["id"] in seen: raise ContractError("taxonomy: duplicate id %s" % n["id"])
            seen.add(n["id"])
        if not all(n["id"].startswith(d["id"] + ".") for n in d["nodes"]): raise ContractError("taxonomy %s: node ids must start with the domain id" % d["id"])
    return t


def taxonomy_nodes(directory=CONTRACTS):
    """{node_id: {"domain", "family", "risk_class", "label"}} (domain ids included), cached per directory."""
    key = str(directory)
    if key not in _TAX:
        out = {}
        for d in taxonomy(directory)["domains"]:
            out[d["id"]] = {"domain": d["id"], "family": d["family"], "risk_class": d["risk_class"], "label": d["label"]}
            for n in d["nodes"]: out[n["id"]] = {"domain": d["id"], "family": d["family"], "risk_class": d["risk_class"], "label": n["label"]}
        _TAX[key] = out
    return _TAX[key]


def load(directory=CONTRACTS):
    """-> {capability_id: contract}. Every *.json except competences.json must be a valid contract; ids are unique."""
    out = {}
    for p in sorted(Path(directory).glob("*.json")):
        if p.name in ("competences.json", "taxonomy.json"): continue
        c = validate(json.loads(p.read_text(encoding="utf-8")), p.name)
        if c["capability"] in out: raise ContractError("%s: duplicate capability %s" % (p.name, c["capability"]))
        out[c["capability"]] = dict(c, _file=p.name)
    return out


def _resolves(ref):
    mod, fn = ref.split(":")
    try: return callable(getattr(importlib.import_module(Path(mod).stem), fn, None))
    except Exception: return False


def catalogue_licences(path=None):
    """{catalog_id: (state, approval_document)} from docs/aurora-omega/catalog/technologies.json; {} when absent (fail closed)."""
    p = Path(path) if path else REPO / "docs" / "aurora-omega" / "catalog" / "technologies.json"
    try: d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError): return {}
    return {t["id"]: (t.get("commercial", {}).get("state"), (t.get("approval") or {}).get("document")) for t in d.get("technologies", [])}


def maturity(c, ledger=None, licences=None, approvals=None, repo=REPO):
    """-> {"state", "level", "reasons": [...], "next": what is missing for the next level}. Pure apart from imports/stat."""
    ledger, licences, approvals = ledger or {}, licences if licences is not None else {}, approvals or {}
    reasons = []
    for e in c["engines"]:
        st = licences.get(e, (None, None))[0]
        if st is None: return {"state": "UNAVAILABLE", "level": None, "reasons": ["engine %s: licence unknown (not in the catalogue)" % e]}
        if st in BAD_LICENCE: return {"state": "UNAVAILABLE", "level": None, "reasons": ["engine %s: licence %s" % (e, st)]}
    level, nxt = "PLANNED", None
    missing_tests = [t for t in c["tests"] if not (Path(repo) / t).is_file()]
    if not _resolves(c["implementation"]): nxt = "implementation %s does not import" % c["implementation"]
    elif not _resolves(c["validator"]): nxt = "validator %s does not import" % c["validator"]
    elif missing_tests: nxt = "test files missing: %s" % missing_tests
    else:
        level = "EXPERIMENTAL"
        led = ledger.get(c["capability"]) or {}
        if not (led.get("real_engine") and led.get("contract_version") == c["contract_version"]):
            nxt = "no real-engine validation recorded for contract %s" % c["contract_version"]
        else:
            level = "VALIDATED"
            gaps = []
            if not c["wired"]: gaps.append("not wired to the API")
            for e in c["engines"]:
                st, doc = licences[e]
                if not (st == "COMMERCIAL_APPROVED" or (st == "COMMERCIAL_CONDITIONAL" and doc)): gaps.append("engine %s: %s without documentary approval" % (e, st))
            if not (approvals.get(c["capability"]) or {}).get("document"): gaps.append("no documentary owner approval for commercial use")
            if gaps: nxt = "; ".join(gaps)
            else: level = "COMMERCIAL"
    cap = "COMMERCIAL" if c["status"] == "VALIDATED" else c["status"]
    if LEVELS.index(level) > LEVELS.index(cap):
        reasons.append("capped at %s by the contract (computed %s)" % (cap, level)); level = cap
    state = {"PLANNED": "UNAVAILABLE", "EXPERIMENTAL": "EXPERIMENTAL", "VALIDATED": "VALIDATED", "COMMERCIAL": "COMMERCIAL"}[level]
    return {"state": state, "level": level, "reasons": reasons, "next": nxt}


def competences(directory=CONTRACTS):
    """The competence map (contracts/competences.json): competence -> capability ids (contracts or registry.SPEC ids),
    with family, taxonomy node (or null) and risk_class, all validated."""
    c = json.loads((Path(directory) / "competences.json").read_text(encoding="utf-8"))
    nodes = taxonomy_nodes(directory)
    for k, d in c["competences"].items():
        if d.get("family") not in aua_defs.FAMILIES: raise ContractError("competence %s: family %r" % (k, d.get("family")))
        if d.get("risk_class") not in aua_defs.RISK_CLASSES: raise ContractError("competence %s: risk_class %r" % (k, d.get("risk_class")))
        if d.get("node") is not None and d["node"] not in nodes: raise ContractError("competence %s: node %r not in the taxonomy" % (k, d["node"]))
    return c


def report(directory=CONTRACTS, ledger=None, licences=None, approvals=None):
    """Competence-level view: for each competence, its contracts with computed maturity, and SPEC ids lacking a contract."""
    cs, comp = load(directory), competences(directory)
    try:
        import registry
        spec = {row[0]: row[2] for row in registry.SPEC}
    except Exception:
        spec = {}
    out = []
    for name, d in comp["competences"].items():
        rows = []
        for cid in d.get("capabilities", []):
            if cid in cs: rows.append(dict(id=cid, contract=cs[cid]["_file"], version=cs[cid]["contract_version"], **maturity(cs[cid], ledger, licences, approvals)))
            elif cid in spec: rows.append({"id": cid, "contract": None, "runtime_spec": True, "implemented": spec[cid], "state": "NO_CONTRACT",
                                           "next": "write a contract for this runtime capability"})
            else: rows.append({"id": cid, "contract": None, "state": "UNKNOWN_ID"})
        out.append({"competence": name, "family": d.get("family"), "node": d.get("node"), "risk_class": d.get("risk_class"), "capabilities": rows, "note": d.get("note")})
    return out


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(HERE))
    print(json.dumps(report(licences=catalogue_licences()), indent=1, ensure_ascii=False))
