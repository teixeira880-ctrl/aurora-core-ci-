"""ConstruPilot end-to-end flow demonstration: Projeto -> Geometria -> Medições -> Materiais -> Quantidades -> Orçamento
-> Verificação. EXPERIMENTAL lab orchestration over omega_pipeline (every engine step is a pipeline execution, recorded in
the ledger). Not imported by app.

The pipeline never chains a non-authorised result. So the flow HALTS after the geometry step and returns the geometry
digest; it continues only when `confirmations.geometry` repeats that digest and names who confirmed it. That confirmation
is a HUMAN step: the flow records it as given, it does not check anyone's qualification, and it is not a professional
validation. Every step is labelled automatic | manual (selection/declared input) | human (confirmation).

run(flow, ledger, key, org, confirmations=None) -> trace
flow = {"project": {"reference", "dxf_text"}, "selection": {"layer", "handle"?},
        "declared": {"height", "openings", "source"}, "deduction_rule", "measurement_profiles"?, "layers", "pricing"?}
"""
import hashlib, json

import omega_pipeline as op

KINDS = ("automatic", "manual", "human")


def digest(obj):
    return "sha256:" + hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _step(trace, name, kind, **kw):
    assert kind in KINDS
    trace["steps"].append(dict({"step": name, "kind": kind}, **kw))


def _exec(trace, name, capability, inp, ledger, key, org):
    r = op.run({"source": "c360_flow", "capability": capability, "input": inp}, key, org, ledger, licences={})
    _step(trace, name, "automatic", capability=capability, execution_id=r.get("execution_id"), result_class=r["result_class"],
          downstream_allowed=r["downstream_allowed"], verified=(r.get("result") or {}).get("validation", {}).get("passed"),
          reason=(r.get("clarification") or r.get("error") or {}).get("reason"))
    return r


def run(flow, ledger, key, org, confirmations=None):
    trace = {"flow": "projeto-geometria-medicoes-materiais-quantidades-orcamento-verificacao", "steps": [], "status": None}
    p = flow["project"]
    _step(trace, "projeto", "manual", reference=p.get("reference"), file_sha256=hashlib.sha256(p["dxf_text"].encode()).hexdigest(),
          note="drawing supplied by the user")
    _step(trace, "selecao", "manual", selection=flow["selection"], note="the user chooses which drawn outline is the room")
    g = _exec(trace, "geometria", "plans.dxf.room_outline", {"dxf_text": p["dxf_text"], "selection": flow["selection"], "reference": p.get("reference")}, ledger, key, org)
    if g["result_class"] != "exploratory":
        trace["status"] = "stopped_at_geometry"; trace["clarification"] = g.get("clarification") or g.get("error"); return trace
    geo = g["result"]
    gd = digest(geo["floor"])
    trace["geometry"] = {"floor": geo["floor"], "digest": gd, "evidence": geo["evidence"]}
    conf = (confirmations or {}).get("geometry")
    if not conf:
        _step(trace, "confirmacao_geometria", "human", status="required", digest=gd,
              note="a person must check the outline against the drawing and confirm this digest before measurements are computed")
        trace["status"] = "awaiting_geometry_confirmation"; return trace
    if conf.get("digest") != gd or not str(conf.get("by") or "").strip():
        _step(trace, "confirmacao_geometria", "human", status="rejected", note="digest mismatch or no confirmer named")
        trace["status"] = "confirmation_rejected"; return trace
    _step(trace, "confirmacao_geometria", "human", status="given", by=conf["by"], role=conf.get("role"), digest=gd,
          note="recorded as given; not a professional validation")
    d = flow["declared"]
    _step(trace, "dados_declarados", "manual", items=["height", "openings"], source=d.get("source"), note="not read from the drawing")
    room = {"floor": geo["floor"], "height": d["height"], "openings": d.get("openings") or []}
    m = _exec(trace, "medicoes", "construction.room.measurements", room, ledger, key, org)
    if m["result_class"] != "exploratory":
        trace["status"] = "stopped_at_measurements"; trace["clarification"] = m.get("clarification") or m.get("error"); return trace
    _step(trace, "materiais", "manual", products=[{"id": L["id"], "product": L["product"].get("name"), "source": L["product"].get("source")} for L in flow["layers"]],
          note="products, rates, coats, packs and waste declared by the user with their sources")
    req = {"room": room, "room_source": geo["room_source"], "deduction_rule": flow["deduction_rule"], "layers": flow["layers"]}
    if flow.get("measurement_profiles"): req["measurement_profiles"] = flow["measurement_profiles"]
    if flow.get("pricing"):
        req["pricing"] = flow["pricing"]
        _step(trace, "precos", "manual", note="unit prices and VAT declared by the user; Aurora supplies no prices")
    q = _exec(trace, "quantidades_orcamento", "construction.coverings.consumption", req, ledger, key, org)
    if q["result_class"] != "exploratory":
        trace["status"] = "stopped_at_quantities"; trace["clarification"] = q.get("clarification") or q.get("error"); return trace
    res = q["result"]
    trace["measurements"] = m["result"]["quantities"]
    trace["quantities"] = [{k: L[k] for k in ("id", "target", "target_quantity", "with_waste", "unit", "packs", "order_quantity")} | {"evidence": L["evidence"]["result_basis"]}
                           for L in res["layers"]]
    trace["quote"] = res.get("quote", {}).get("totals")
    engine_steps = [s for s in trace["steps"] if s["kind"] == "automatic"]
    ok = all(s["verified"] is True and s["result_class"] == "exploratory" for s in engine_steps)
    _step(trace, "verificacao", "automatic", engine_checks_passed=ok, result_classes=sorted({s["result_class"] for s in engine_steps}),
          downstream_allowed=any(s["downstream_allowed"] for s in engine_steps),
          note="each engine re-verified its own result; nothing is authorised for downstream use (all EXPERIMENTAL)")
    trace["status"] = "completed_exploratory" if ok else "verification_failed"
    trace["summary"] = {k: [s["step"] for s in trace["steps"] if s["kind"] == k] for k in KINDS}
    return trace
