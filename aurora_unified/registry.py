"""Capability registry. State is computed, never declared:
AVAILABLE  = probe ok AND a validation-ledger entry from a real-engine run exists for the current build
EXPERIMENTAL = implemented + probe ok, but no real-engine validation recorded
DEGRADED   = works with a known restriction     UNAVAILABLE = not implemented / policy / probe failed"""
import json, time
import config
import core_client, worker_client

LEDGER = config.DATA / "validation_ledger.json"
VERSION = "0.3.1"


def official_version():
    """Official Aurora version from C:\\AuroraAPI\\VERSION (read-only; the launcher owns that file)."""
    try: return (config.ROOT.parent / "VERSION").read_text(encoding="utf-8").strip()[:40] or None
    except (OSError, AttributeError): return None


def ledger():
    try: return json.loads(LEDGER.read_text(encoding="utf-8"))
    except (OSError, ValueError): return {}


def record(cap, evidence, real_engine=True):
    """Called ONLY by the real-test runner on the Acer (never by the server at request time)."""
    d = ledger(); d[cap] = {"ts": int(time.time()), "evidence": evidence, "real_engine": bool(real_engine), "version": VERSION, "official_version": official_version()}
    config.DATA.mkdir(parents=True, exist_ok=True)
    LEDGER.write_text(json.dumps(d, indent=2), encoding="utf-8")


# id, group, implemented, probe, limits, reason_if_off, max_state, always_degraded_note
SPEC = [
    ("chat.completions", "core", True, "model", "text only; buffered SSE on chat; no live tokens; core cap 2 MiB; effective context unverified", None, None, None),
    ("responses", "core", True, "model", "stateless; no streaming; function tools executed by the client", None, None, None),
    ("messages", "core", True, "model", "no streaming; thinking unsupported", None, None, None),
    ("tools.function_calling", "core", True, "model", "passed through to the model; correctness depends on the model", None, None, None),
    ("models.list", "gateway", True, "none", "", None, None, None),
    ("embeddings", "core", True, "model", "bge-m3, 1024 dimensions, up to 64 inputs; use a new vector index (model name aurora-embed-m3)", None, None, None),
    ("calculations.concrete_volume", "core", True, "core", "deterministic Decimal engine in the core; /v1/aurora/run also accepts written dimensions (a x b x c with mm|cm|m, element count, waste percent) parsed without LLM", None, None, None),
    ("calculations.table", "worker", True, "worker:rc_table", "CSV up to 192 KB / 1000 rows; exact rational arithmetic", None, None, None),
    ("calculations.science", "worker", True, "worker:rc577_science", "exact interpolating-polynomial derivative/integral, up to 12 rational samples", None, None, None),
    ("calculations.construction", "worker", True, "worker:cp_engines", "ConstruPilot engines (EN 1992 rebar, EN 1993 profiles, beam statics) + Aurora quantities (walls, rebar weight, slab, excavation); parameters chosen by the model and accepted only if written in the request; via /v1/aurora/run", None, None, None),
    ("evidence.search", "worker", True, "worker:rc59_research", "lexical (all terms in one passage), verified citations; not semantic", None, None, None),
    ("files", "gateway", True, "none", "private per-key store, TTL 1 h, quotas; types pdf/png/jpg/csv/txt/ifc/dwg; needs explicit scope", None, None, None),
    ("documents.pdf", "worker", True, "worker:rc_pdf", "PDFium parse in a subprocess without privilege isolation; <=8 MiB, <=8 pages per call; explicit scope required", None, None, None),
    ("ocr", "worker", True, "worker:rc_ocr", "Tesseract English only", None, None, "english-only"),
    ("vision", "worker", True, "worker:rc_vision", "qwen3-vl via Ollama; PNG/JPEG <=5 MiB; shares the core slot through a lease", None, None, None),
    ("extraction.structured", "orchestrator", True, "model", "LLM extraction; every value is checked against the source text, ungrounded values are flagged", None, None, None),
    ("orchestration.multi_engine", "orchestrator", True, "model", "rule-based planner + LLM parsing; deterministic engines compute; abstains when values are not grounded", None, None, None),
    ("memory.isolated", "worker", True, "worker:rc59_research", "per key-label+tenant notes (<=32 x 128 KB), lexical retrieval; action recall returns whole notes by term overlap, or bge-m3 embedding recall (threshold=floor=0.60, lexical rule then has no effect) when AUA_MEMORY_EMBED_DIR is set (off by default) and /v1/aurora/run chat injects them (options.memory=false disables), with reference validation", None, None, None),
    ("plans.ifc_inventory", "worker", True, "worker:ifc.exe", "inventory only: the engine reports measurement_authorized=false, production_ready=false", None, "EXPERIMENTAL", None),
    ("plans.dwg_inventory", "worker", True, "worker:dwg.exe", "inventory only: the engine reports measurement_authorized=false, production_ready=false", None, "EXPERIMENTAL", None),
    ("plans.interpretation", "worker", False, None, "", "no validated plan-interpretation pipeline (only structural inventories exist)", None, None),
    ("streaming", "gateway", False, None, "", "live token streaming not implemented; buffered SSE available on chat.completions", None, None),
    ("chat.buffered_sse", "gateway", True, "model", "chat only; full inference before SSE response; no live token streaming", None, "EXPERIMENTAL", None),
    ("json_schema.strict", "gateway", False, None, "", "no validator available in the core environment", None, None),
    ("audio", "core", False, None, "", "voice NOT_INTEGRATED in core", None, None),
    ("images.generation", "core", False, None, "", "no image generation engine", None, None),
    ("search.web", "core", False, None, "", "external network access is not exposed remotely (SSRF policy)", None, None),
    ("agents", "core", False, None, "", "disabled externally by policy", None, None),
    ("sandbox", "core", False, None, "", "disabled externally by policy", None, None),
    ("studio", "core", False, None, "", "disabled externally by policy", None, None),
]


async def snapshot():
    health = await core_client.core_health()
    g = await core_client.guardian_status() if health else None
    ws = await worker_client.status()
    eng = (ws or {}).get("engines", {})
    def probe(p):
        if p == "none": return True, None
        if p == "core": return bool(health), "Aurora core not reachable"
        if p == "model": return bool(health and g is not None), "Aurora core not reachable"
        if not ws: return False, "engine worker not reachable"
        name = p.split(":", 1)[1]
        if name.endswith(".exe"): ok = bool(eng.get(name))
        else: ok = str(eng.get(name, "")).startswith("importable")
        if name == "rc_ocr": ok = ok and eng.get("tesseract") == "found"
        return ok, "engine %s not available in the worker" % name
    led, out = ledger(), []
    for cid, grp, impl, pr, limits, off, cap, deg in SPEC:
        if not impl: state, why = "UNAVAILABLE", off
        else:
            ok, why = probe(pr)
            if not ok: state = "UNAVAILABLE"
            elif cid in led and led[cid].get("real_engine") and led[cid].get("version") == VERSION: state, why = "AVAILABLE", None
            elif cid in led and led[cid].get("real_engine"): state, why = "EXPERIMENTAL", "validation recorded for an older build (%s); re-run the real tests" % led[cid].get("version")
            else: state, why = "EXPERIMENTAL", "implemented; no real-engine validation recorded yet"
            if ok and state == "AVAILABLE" and deg: state, why = "DEGRADED", "validated, with a known restriction: " + deg
            if ok and cap == "EXPERIMENTAL" and state in ("AVAILABLE", "DEGRADED"): state, why = "EXPERIMENTAL", "capped: the engine itself declares it is not production-ready"
        e = {"id": cid, "state": state, "component": grp}
        if why: e["reason"] = why
        if limits: e["limits"] = limits
        if cid in led: e["validated"] = {"ts": led[cid]["ts"], "version": led[cid].get("version")}
        out.append(e)
    fq = bool(g and "scheduler" in g)
    return {"object": "aurora.capabilities", "gateway_version": VERSION, "official_version": official_version(), "core": {"reachable": bool(health), "version": (health or {}).get("version"), "guardian": (g or {}).get("version"),
            "fair_queue": fq, "cancel_on_disconnect": bool(g and g.get("cancel_on_disconnect"))},
            "worker": {"reachable": bool(ws), "version": (ws or {}).get("worker_version")},
            "models": ["aurora-fast", "aurora-pro", "aurora-embed-m3"], "capabilities": out}
