"""Model registry: models are DATA entries (registry_data/models.json), runtimes are ADAPTERS, selection is a PURE function.
Adding a model = adding an entry; adding a runtime = registering one adapter class. The core is not rebuilt for either.
Not wired: the gateway still resolves aliases through config/the core; nothing here runs at request time. Stdlib only.

Licence state is READ from the Omega catalogue (catalog_id), never copied here. For purpose "commercial" a model is eligible
only when its catalogue state is COMMERCIAL_APPROVED, or COMMERCIAL_CONDITIONAL with a documentary approval; BLOCKED,
RESEARCH_ONLY, LEGAL_REVIEW_REQUIRED and unknown ids are never eligible for any purpose except "research" (RESEARCH_ONLY).
Today's production aliases are recorded as origin "pre-existing": the registry reports their licence gap, it does not
block them (it is not in the request path).

Activation log: append-only JSON lines {ts, action: activate|deactivate|disable|enable, alias?, model, by, reason}. The
current binding of an alias, the disabled set and rollback are all derived by replaying it; nothing is ever rewritten.
"""
import json, time

import aua_defs
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODELS = HERE / "registry_data" / "models.json"
CAPS = ("chat", "reasoning", "code", "vision", "ocr", "embeddings", "rerank", "segmentation", "document_layout")
RUNTIMES = ("ollama", "python", "onnx", "external_binary", "llama_cpp", "vllm")
APPROVALS = ("NOT_REVIEWED", "APPROVED_INTERNAL", "APPROVED_COMMERCIAL", "REJECTED")
SCOPES_OK = ("chat", "embeddings", "vision", "documents")
STATES = ("CANDIDATE", "PRE_EXISTING")
PURPOSES = ("commercial", "internal", "research")
OK_COMMERCIAL = ("COMMERCIAL_APPROVED",)
NEVER = ("BLOCKED", "LEGAL_REVIEW_REQUIRED")


class RegistryError(ValueError):
    pass


# ---------------------------------------------------------------- entries
def validate(m):
    errs = []
    for k, t in (("id", str), ("catalog_id", str), ("runtime", str), ("runtime_ref", str), ("capabilities", list),
                 ("hardware", dict), ("origin", str), ("version", dict), ("restrictions", list)):
        if not isinstance(m.get(k), t): errs.append("%s must be %s" % (k, t.__name__))
    if errs: raise RegistryError("%s: %s" % (m.get("id", "?"), "; ".join(errs)))
    if m["runtime"] not in RUNTIMES: errs.append("runtime %r not in %s" % (m["runtime"], RUNTIMES))
    if not m["capabilities"] or any(c not in CAPS for c in m["capabilities"]): errs.append("capabilities must be a non-empty subset of %s" % (CAPS,))
    if m["origin"] not in STATES: errs.append("origin must be one of %s" % (STATES,))
    hw = m["hardware"]
    for k in ("ram_mb", "vram_mb"):
        if not isinstance(hw.get(k), int) or hw[k] < 0: errs.append("hardware.%s must be a non-negative int (estimate)" % k)
    if not isinstance(hw.get("gpu_required"), bool): errs.append("hardware.gpu_required must be bool")
    if hw.get("basis") not in ("measured", "estimate_from_file_size", "vendor_card"): errs.append("hardware.basis must say where the numbers come from")
    ai = m.get("aurora_identity")
    if not isinstance(ai, dict) or not str(ai.get("public_name", "")).startswith("Aurora "): errs.append("aurora_identity.public_name must be an 'Aurora ...' name")
    if isinstance(ai, dict) and ai.get("family") not in aua_defs.FAMILIES: errs.append("aurora_identity.family must be in aua_defs.FAMILIES")
    if m.get("approval_state") not in APPROVALS: errs.append("approval_state must be one of %s" % (APPROVALS,))
    if m.get("approval_state") == "APPROVED_COMMERCIAL" and not (m.get("approval") or {}).get("document"):
        errs.append("APPROVED_COMMERCIAL needs approval.document (a documentary owner approval)")
    sc = m.get("scopes")
    if not isinstance(sc, list) or not sc or any(x not in SCOPES_OK for x in sc): errs.append("scopes must be a non-empty subset of %s" % (SCOPES_OK,))
    lim = m.get("limits")
    if not isinstance(lim, dict) or lim.get("basis") not in ("measured", "vendor_card", "not_measured"): errs.append("limits.basis must say where limits come from")
    me = m.get("metrics") or {}
    if me.get("measured") is not None and not me.get("evidence"): errs.append("measured metrics need an evidence file (no invented benchmark)")
    if errs: raise RegistryError("%s: %s" % (m["id"], "; ".join(errs)))
    return m


def load(path=MODELS):
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    out = {}
    for m in d["models"]:
        validate(m)
        if m["id"] in out: raise RegistryError("duplicate model id %s" % m["id"])
        out[m["id"]] = m
    return out


# ---------------------------------------------------------------- licences (read from the catalogue)
def catalogue(path=None):
    p = Path(path) if path else HERE.parent / "docs" / "aurora-omega" / "catalog" / "technologies.json"
    try: d = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError): return {}
    return {t["id"]: {"state": (t.get("commercial") or {}).get("state"), "approval": (t.get("approval") or {}).get("document"),
                      "conditions": (t.get("commercial") or {}).get("conditions", [])} for t in d.get("technologies", [])}


def catalogue_entries(path=None):
    """Full catalogue rows by id (provenance: name, organisation, source, declared licences). {} when absent."""
    p = Path(path) if path else HERE.parent / "docs" / "aurora-omega" / "catalog" / "technologies.json"
    try: return {t["id"]: t for t in json.loads(p.read_text(encoding="utf-8")).get("technologies", [])}
    except (OSError, ValueError): return {}


def attribution(m, entries):
    """Public line that keeps the third party's authorship visible. None when provenance is unknown (then the model may
    not be shown under an Aurora name at all)."""
    t = entries.get(m["catalog_id"])
    if not t or not t.get("organization") or not t.get("name"): return None
    w = ((t.get("licenses") or {}).get("weights") or {}).get("declared") if isinstance(t.get("licenses"), dict) else None
    upstream = t["name"].split(" (")[0]
    return "%s utiliza o modelo %s, desenvolvido por %s%s. A Aurora não é autora do modelo." % (
        m["aurora_identity"]["public_name"], upstream, t["organization"], " (licença declarada: %s)" % w if w else "")


def licence_gate(m, cat, purpose):
    """-> (eligible, reason)."""
    if purpose not in PURPOSES: raise RegistryError("purpose must be one of %s" % (PURPOSES,))
    lic = cat.get(m["catalog_id"])
    if not lic or not lic["state"]: return False, "licence unknown: %s not in the catalogue" % m["catalog_id"]
    st = lic["state"]
    if st in NEVER: return False, "licence %s" % st
    if st == "RESEARCH_ONLY": return (purpose == "research"), "licence RESEARCH_ONLY"
    if purpose == "commercial":
        if m.get("approval_state") != "APPROVED_COMMERCIAL": return False, "model approval_state %s (needs APPROVED_COMMERCIAL with a document)" % m.get("approval_state")
        if st in OK_COMMERCIAL: return True, "COMMERCIAL_APPROVED"
        if st == "COMMERCIAL_CONDITIONAL" and lic["approval"]: return True, "COMMERCIAL_CONDITIONAL with approval %s" % lic["approval"]
        return False, "%s without documentary approval" % st
    return True, st


# ---------------------------------------------------------------- runtime adapters (probe only)
class Adapter:
    runtime = None

    def probe(self, m, inventory):
        """inventory: what the machine reported (e.g. acer_inventory.py output). -> {"present": bool|None, "detail"}"""
        raise NotImplementedError


class OllamaAdapter(Adapter):
    runtime = "ollama"

    def probe(self, m, inventory):
        o = (inventory or {}).get("ollama")
        if not o or "models" not in o: return {"present": None, "detail": "no Ollama inventory"}
        tags = {x.get("name"): x for x in o["models"]}
        hit = tags.get(m["runtime_ref"])
        if not hit: return {"present": False, "detail": "tag %s not in Ollama" % m["runtime_ref"]}
        want = m["version"].get("digest")
        if want and hit.get("digest") and hit["digest"] != want:
            return {"present": False, "detail": "tag present but digest differs (%s… != %s…)" % (hit["digest"][:12], want[:12])}
        return {"present": True, "detail": "tag and digest match" if want else "tag present (no digest pinned)"}


class PythonPackageAdapter(Adapter):
    runtime = "python"

    def probe(self, m, inventory):
        pys = (inventory or {}).get("pythons")
        if not pys: return {"present": None, "detail": "no Python inventory"}
        name, _, ver = m["runtime_ref"].partition("==")
        for exe, info in pys.items():
            got = (info.get("packages") or {}).get(name)
            if got and (not ver or got == ver): return {"present": True, "detail": "%s %s in %s" % (name, got, exe)}
        return {"present": False, "detail": "%s not installed in any inventoried interpreter" % m["runtime_ref"]}


class LlamaCppAdapter(Adapter):
    """runtime_ref = GGUF file name; version.digest = its sha256. inventory["gguf_files"] = [{"name", "sha256"}] (read-only scan)."""
    runtime = "llama_cpp"

    def probe(self, m, inventory):
        fs = (inventory or {}).get("gguf_files")
        if fs is None: return {"present": None, "detail": "no GGUF inventory"}
        hit = [f for f in fs if f.get("name") == m["runtime_ref"]]
        if not hit: return {"present": False, "detail": "GGUF %s not found" % m["runtime_ref"]}
        want = m["version"].get("digest")
        if want and not any(f.get("sha256") == want for f in hit): return {"present": False, "detail": "GGUF present but sha256 differs"}
        return {"present": True, "detail": "GGUF and sha256 match" if want else "GGUF present (no digest pinned)"}


class VllmAdapter(Adapter):
    """runtime_ref = served model id; inventory["vllm"] = {"models": [{"id", "root"?}]} as /v1/models reports it."""
    runtime = "vllm"

    def probe(self, m, inventory):
        v = (inventory or {}).get("vllm")
        if not v or "models" not in v: return {"present": None, "detail": "no vLLM inventory"}
        ids = {x.get("id") for x in v["models"]}
        return {"present": m["runtime_ref"] in ids, "detail": "served by vLLM" if m["runtime_ref"] in ids else "%s not served" % m["runtime_ref"]}


ADAPTERS = {}


def register_adapter(cls):
    if cls.runtime not in RUNTIMES: raise RegistryError("unknown runtime %r" % cls.runtime)
    ADAPTERS[cls.runtime] = cls()
    return cls


register_adapter(OllamaAdapter)
register_adapter(PythonPackageAdapter)
register_adapter(LlamaCppAdapter)
register_adapter(VllmAdapter)


def probe(m, inventory):
    a = ADAPTERS.get(m["runtime"])
    return a.probe(m, inventory) if a else {"present": None, "detail": "no adapter for runtime %s" % m["runtime"]}


# ---------------------------------------------------------------- activation log (append-only)
class ActivationLog:
    ACTIONS = ("activate", "deactivate", "disable", "enable")

    def __init__(self, path):
        self.path = Path(path)

    def events(self):
        try: return [json.loads(l) for l in self.path.read_text(encoding="utf-8").splitlines() if l.strip()]
        except OSError: return []

    def append(self, action, model, by, reason, alias=None, models=None):
        if action not in self.ACTIONS: raise RegistryError("action %r" % action)
        if not by or not reason: raise RegistryError("every change needs 'by' and 'reason'")
        if action in ("activate", "deactivate") and not alias: raise RegistryError("%s needs an alias" % action)
        if models is not None and model not in models: raise RegistryError("unknown model %s" % model)
        if action == "activate" and model in self.disabled(): raise RegistryError("model %s is disabled" % model)
        ev = {"ts": time.time(), "action": action, "alias": alias, "model": model, "by": by, "reason": reason}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a", encoding="utf-8") as f: f.write(json.dumps(ev, ensure_ascii=False) + "\n")
        return ev

    def disabled(self):
        s = set()
        for e in self.events():
            if e["action"] == "disable": s.add(e["model"])
            elif e["action"] == "enable": s.discard(e["model"])
        return s

    def history(self, alias):
        """Bindings of an alias in order; a deactivate pushes None."""
        h = []
        for e in self.events():
            if e.get("alias") == alias: h.append(e["model"] if e["action"] == "activate" else None)
        return h

    def current(self, alias):
        h = self.history(alias)
        cur = h[-1] if h else None
        return None if cur in self.disabled() else cur

    def activate_commercial(self, alias, model, by, reason, models, cat):
        """NEW production bindings: refused unless the model is commercially eligible (catalogue licence state AND the
        model's own APPROVED_COMMERCIAL with a document). Existing bindings are not touched (reported by status())."""
        if model not in models: raise RegistryError("unknown model %s" % model)
        ok, why = licence_gate(models[model], cat, "commercial")
        if not ok: raise RegistryError("commercial activation blocked: %s" % why)
        return self.append("activate", model, by, reason, alias=alias, models=models)

    def rollback(self, alias, by, reason):
        """Re-activate the most recent earlier binding that differs from the current one and is not disabled."""
        h, cur, dis = self.history(alias), self.current(alias), self.disabled()
        for prev in reversed(h[:-1] if h else []):
            if prev and prev != cur and prev not in dis:
                return self.append("activate", prev, by, "rollback: " + reason, alias=alias)
        raise RegistryError("no earlier usable binding for alias %s" % alias)


# ---------------------------------------------------------------- selection (pure)
def select(models, capability, purpose, hardware, cat, inventory=None, disabled=()):
    """-> {"chosen": id|None, "ranked": [...], "rejected": [{id, reasons}]}. Deterministic: same inputs, same answer.
    Ranking among eligible models: installed first, then the smallest RAM estimate, then id. There is NO quality score:
    no benchmark of these models has been run here, so none is invented; quality enters only once measured.
    hardware: {"ram_mb": int, "vram_mb": int, "gpu": bool} of the target machine (measured, not assumed)."""
    if capability not in CAPS: raise RegistryError("capability %r not in %s" % (capability, CAPS))
    ok, rejected = [], []
    for mid in sorted(models):
        m, why = models[mid], []
        if capability not in m["capabilities"]: continue
        if mid in disabled: why.append("disabled in the activation log")
        el, lr = licence_gate(m, cat, purpose)
        if not el: why.append(lr)
        hw = m["hardware"]
        if hw["gpu_required"] and not hardware.get("gpu"): why.append("needs a GPU")
        if hw["vram_mb"] and hardware.get("gpu") and hw["vram_mb"] > hardware.get("vram_mb", 0): why.append("needs %d MB VRAM" % hw["vram_mb"])
        if hw["ram_mb"] > hardware.get("ram_mb", 0): why.append("needs %d MB RAM" % hw["ram_mb"])
        pr = probe(m, inventory) if inventory is not None else {"present": None}
        if pr["present"] is False: why.append("not installed: " + pr["detail"])
        if why: rejected.append({"id": mid, "reasons": why}); continue
        ok.append((0 if pr["present"] else 1, hw["ram_mb"], mid, lr, pr))   # no invented quality score: installed, smaller, id
    ok.sort()
    ranked = [{"id": r[2], "installed": r[4]["present"], "licence": r[3]} for r in ok]
    return {"capability": capability, "purpose": purpose, "chosen": ranked[0]["id"] if ranked else None, "ranked": ranked, "rejected": rejected}


def status(models, cat, inventory=None, log=None):
    """Per-model view for operators: licence per purpose, presence, current alias bindings, disabled flag."""
    dis = log.disabled() if log else set()
    out = []
    for mid in sorted(models):
        m = models[mid]
        lic = cat.get(m["catalog_id"]) or {}
        out.append({"id": mid, "origin": m["origin"], "runtime": "%s:%s" % (m["runtime"], m["runtime_ref"]), "capabilities": m["capabilities"],
                    "licence_state": lic.get("state"), "documentary_approval": lic.get("approval"),
                    "commercial_eligible": licence_gate(m, cat, "commercial")[0], "present": probe(m, inventory)["present"] if inventory is not None else None,
                    "disabled": mid in dis, "aliases": m.get("aliases", []), "public_name": m["aurora_identity"]["public_name"],
                    "approval_state": m["approval_state"], "scopes": m["scopes"],
                    "note": "pre-existing production binding: licence gap reported, not enforced (registry not wired)" if m["origin"] == "PRE_EXISTING" and not licence_gate(m, cat, "commercial")[0] else None})
    return out
