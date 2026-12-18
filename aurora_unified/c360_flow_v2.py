"""ConstruPilot flow v2: Projeto -> Interpretação -> Elementos (confirmação humana) -> Geometria -> Medições -> Quantidades
-> Materiais -> Orçamento -> Verificação -> Relatório. EXPERIMENTAL lab orchestration over omega_pipeline (every engine step is
a pipeline execution recorded in the ledger). Not imported by app. c360_flow.py (v1, single selected outline) is unchanged.

Every step record states: kind (automatic | manual = declared or selected by the user | human = confirmation), engine
(capability and contract version, or null), evidence, limitations and validation_state. Nothing is presented as more than
it is: all engines are EXPERIMENTAL; a human confirmation is recorded as given and is NOT a professional validation;
nothing is authorised for downstream use.

The flow HALTS after the interpretation and returns a digest of the element candidates (rooms, walls, openings, dimension
contradictions). It continues only when confirmations.elements repeats that digest, names who confirmed, and acknowledges
EVERY dimension-text contradiction and display-scale error by handle (measurements always use the drawn geometry).
Opening heights are never read from a plan: each opening used in a room must have a declared height. Openings are
assigned to rooms either by the user (a list) or by accepting the analysis's automatic proposal ("proposal"); only openings
whose proposal status is single or shared are ever proposed, and a manual list is compared with the proposal in the trace.

run(flow, ledger, key, org, confirmations=None) -> trace;  report_md(trace) -> Markdown report
flow = {"project": {"reference", "dxf_text"},
        "interpretation": {"layer_roles", "wall_thickness", "snap_tolerance"},          # declared by the user
        "rooms": {<room handle>: {"height": {value, unit}, "openings": [{"handle", "height": {value, unit}}] | "proposal",
                                  "opening_heights"?: {<opening handle>: {value, unit}},   # with "proposal"
                                  "layers"?: [...consumption layers...], "deduction_rule"?: ..., "pricing"?: ...}},
        "declared_source": {"kind", "reference"},                                       # where heights etc. come from
        "measurement_profiles"?: [...], "additional"?: [{"id", "capability", "input"}]} # other engines (formwork, rebar...)
"""
import hashlib, json

import omega_pipeline as op

KINDS = ("automatic", "manual", "human")
FLOW = "projeto-interpretacao-elementos-geometria-medicoes-quantidades-materiais-orcamento-verificacao-relatorio"


def digest(obj):
    return "sha256:" + hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _rec(trace, step, kind, engine=None, evidence=None, limitations=None, validation_state=None, **kw):
    assert kind in KINDS
    trace["steps"].append(dict({"step": step, "kind": kind, "engine": engine, "evidence": evidence, "limitations": limitations or [],
                                "validation_state": validation_state}, **kw))


def _exec(trace, step, capability, inp, ctx):
    r = op.run({"source": "c360_flow_v2", "capability": capability, "input": inp}, ctx["key"], ctx["org"], ctx["ledger"], licences={})
    res = r.get("result") or {}
    passed = (res.get("validation") or {}).get("passed")
    state = ("experimental_self_verified" if passed is True and r["result_class"] == "exploratory" else
             "abstained" if r["result_class"] == "abstained" else "verification_failed" if passed is False else r["result_class"])
    _rec(trace, step, "automatic", engine={"capability": capability, "contract_version": res.get("contract_version")},
         evidence={"execution_id": r.get("execution_id"), "result_class": r["result_class"], "self_verification": passed},
         limitations=list(res.get("limitations") or [])[:6], validation_state=state, downstream_allowed=r["downstream_allowed"],
         reason=(r.get("clarification") or r.get("error") or {}).get("reason"))
    return r


def _stop(trace, status, r=None):
    trace["status"] = status
    if r is not None: trace["clarification"] = r.get("clarification") or r.get("error")
    trace["summary"] = {k: [s["step"] for s in trace["steps"] if s["kind"] == k] for k in KINDS}
    return trace


def run(flow, ledger, key, org, confirmations=None):
    ctx = {"ledger": ledger, "key": key, "org": org}
    trace = {"flow": FLOW, "version": "2", "steps": [], "status": None}
    p = flow["project"]
    sha = hashlib.sha256(p["dxf_text"].encode()).hexdigest()
    _rec(trace, "projeto", "manual", evidence={"reference": p.get("reference"), "file_sha256": sha}, validation_state="declared_by_user",
         note="drawing supplied by the user")
    it = flow["interpretation"]
    _rec(trace, "parametros_interpretacao", "manual", evidence={k: it.get(k) for k in ("layer_roles", "wall_thickness", "snap_tolerance")},
         validation_state="declared_by_user", note="layer roles, wall thickness range and snap tolerance are declared, never assumed")
    a = _exec(trace, "interpretacao", "plans.dxf.analysis", dict(it, dxf_text=p["dxf_text"], reference=p.get("reference")), ctx)
    if a["result_class"] != "exploratory": return _stop(trace, "stopped_at_interpretation", a)
    ar = a["result"]
    cand, uc = ar.get("candidates") or {}, ar["unit_checks"]
    issues = sorted(set(uc["dimension_text_contradictions"]) | set(uc["display_scale_errors"]) | set(uc["stored_measurement_mismatches"]))
    elements = {"rooms": [{"handle": r["handle"], "label": r.get("label"), "outline_m": r["outline_m"]} for r in cand.get("rooms", [])],
                "walls": [{"handles": w["handles"], "thickness_m": w["thickness_m"], "length_m": w["length_m"]} for w in cand.get("walls", [])],
                "openings": [{"handle": o["handle"], "role": o["role"], "width_m": o["width_m"], "host_wall": o.get("host_wall"),
                              "rooms_proposed": o.get("rooms_proposed", []), "room_proposal_status": o.get("room_proposal_status"),
                              "insert_m": o.get("insert_m"), "rotation_deg": o.get("rotation_deg")} for o in cand.get("openings", [])],
                "dimension_issues": issues}
    ed = digest(elements)
    trace["elements"] = dict(elements, digest=ed)
    conf = (confirmations or {}).get("elements")
    if not conf:
        _rec(trace, "confirmacao_elementos", "human", evidence={"digest": ed, "dimension_issues": issues}, validation_state="required",
             note="a person checks rooms, walls, openings and every dimension issue against the drawing and confirms this digest")
        return _stop(trace, "awaiting_element_confirmation")
    missing_ack = [h for h in issues if h not in (conf.get("acknowledged_dimension_issues") or [])]
    if conf.get("digest") != ed or not str(conf.get("by") or "").strip() or missing_ack:
        _rec(trace, "confirmacao_elementos", "human", evidence={"digest_expected": ed, "unacknowledged_dimension_issues": missing_ack},
             validation_state="rejected", note="digest mismatch, no confirmer named, or dimension issues not acknowledged")
        return _stop(trace, "confirmation_rejected")
    _rec(trace, "confirmacao_elementos", "human", evidence={"digest": ed, "by": conf["by"], "role": conf.get("role"), "acknowledged_dimension_issues": issues},
         validation_state="human_confirmed_recorded", note="recorded as given; not a professional validation; measurements use the drawn geometry")

    rooms_by = {r["handle"]: r for r in cand.get("rooms", [])}
    open_by = {o["handle"]: o for o in cand.get("openings", [])}
    src = flow.get("declared_source")
    if not (isinstance(src, dict) and src.get("kind") and src.get("reference")):
        _rec(trace, "dados_declarados", "manual", validation_state="missing", note="declared_source {kind, reference} required for heights")
        return _stop(trace, "missing_declared_source")
    _rec(trace, "dados_declarados", "manual", evidence={"source": src, "rooms": sorted(flow["rooms"])}, validation_state="declared_by_user",
         note="room heights and opening heights are not in a plan: declared by the user")
    out_rooms, quotes = {}, []
    for h, spec in sorted(flow["rooms"].items()):
        if h not in rooms_by:
            _rec(trace, "geometria_%s" % h, "manual", validation_state="rejected", note="room handle not among the confirmed candidates")
            return _stop(trace, "unknown_room")
        rc = rooms_by[h]
        proposed = sorted(o["handle"] for o in cand.get("openings", []) if h in (o.get("rooms_proposed") or []))
        prop_ev = [dict(e, opening=o["handle"]) for o in cand.get("openings", []) for e in (o.get("room_proposal_evidence") or []) if e["room"] == h]
        use_proposal = spec.get("openings") == "proposal"
        wanted = [{"handle": x, "height": (spec.get("opening_heights") or {}).get(x)} for x in proposed] if use_proposal else list(spec.get("openings") or [])
        ops = []
        for o in wanted:
            oc = open_by.get(o.get("handle"))
            if oc is None or not o.get("height"):
                _rec(trace, "atribuicao_vaos_%s" % h, "human" if use_proposal else "manual", validation_state="rejected",
                     evidence={"room": h, "proposed": proposed}, note="opening %r unknown or without declared height" % o.get("handle"))
                return _stop(trace, "opening_without_declared_height")
            ops.append({"id": oc["handle"], "kind": oc["role"] if oc["role"] in ("door", "window") else "other",
                        "width": {"value": oc["width_m"], "unit": "m"}, "height": o["height"], "count": 1})
        room = {"floor": {"unit": "m", "outline": rc["outline_m"]}, "height": spec["height"], "openings": ops}
        declared = sorted(o["id"] for o in ops)
        if use_proposal:
            _rec(trace, "atribuicao_vaos_%s" % h, "human", evidence={"room": h, "opening_handles": declared, "proposal_evidence": prop_ev},
                 validation_state="proposal_confirmed",
                 note="automatic proposal from plans.dxf.analysis (room outline edge collinear with the host wall line and overlapping the opening span), accepted by the user; heights declared")
        else:
            _rec(trace, "atribuicao_vaos_%s" % h, "manual", evidence={"room": h, "opening_handles": declared, "proposed": proposed,
                 "agreement": "matches_proposal" if declared == proposed else "manual_override",
                 "only_declared": sorted(set(declared) - set(proposed)), "only_proposed": sorted(set(proposed) - set(declared))},
                 validation_state="declared_by_user", note="the user assigns openings to this room; the automatic proposal is recorded for comparison")
        _rec(trace, "geometria_%s" % h, "automatic", engine={"capability": "plans.dxf.analysis", "contract_version": ar.get("contract_version")},
             evidence={"room": h, "label": rc.get("label"), "outline_from": "confirmed plan polyline", "openings_width_from": "plan block extents",
                       "openings_assignment_from": "atribuicao_vaos_%s" % h, "heights_from": "declared"},
             validation_state="assembled_from_confirmed_and_declared_inputs")
        m = _exec(trace, "medicoes_%s" % h, "construction.room.measurements", room, ctx)
        if m["result_class"] != "exploratory": return _stop(trace, "stopped_at_measurements", m)
        out_rooms[h] = {"label": rc.get("label"), "measurements": m["result"]["quantities"],
                        "provenance": {"outline_from": h, "openings": [{"handle": o["id"], "width_m": o["width"]["value"], "height": o["height"]} for o in ops],
                                       "room_height": spec["height"], "height_source": src, "measurement_execution": m.get("execution_id")}}
        if spec.get("layers"):
            _rec(trace, "materiais_%s" % h, "manual", evidence=[{"id": L["id"], "product": L["product"].get("name"), "source": L["product"].get("source")} for L in spec["layers"]],
                 validation_state="declared_by_user", note="products, rates, coats, packs and waste declared with their sources")
            req = {"room": room, "room_source": {"kind": "plan", "reference": "%s (sha256 %s) room %s" % (p.get("reference"), sha[:12], h)},
                   "deduction_rule": spec["deduction_rule"], "layers": spec["layers"]}
            if flow.get("measurement_profiles"): req["measurement_profiles"] = flow["measurement_profiles"]
            if spec.get("pricing"):
                req["pricing"] = spec["pricing"]
                _rec(trace, "precos_%s" % h, "manual", validation_state="declared_by_user", note="unit prices and VAT declared by the user; Aurora supplies no prices")
            q = _exec(trace, "quantidades_%s" % h, "construction.coverings.consumption", req, ctx)
            if q["result_class"] != "exploratory": return _stop(trace, "stopped_at_quantities", q)
            out_rooms[h]["quantities"] = [{k: L[k] for k in ("id", "target", "target_quantity", "with_waste", "unit", "packs", "order_quantity")} for L in q["result"]["layers"]]
            if q["result"].get("quote"): quotes.append({"room": h, "totals": q["result"]["quote"].get("totals")})
    extra = []
    for a2 in flow.get("additional") or []:
        r2 = _exec(trace, "quantidades_%s" % a2["id"], a2["capability"], a2["input"], ctx)
        if r2["result_class"] != "exploratory": return _stop(trace, "stopped_at_additional", r2)
        extra.append({"id": a2["id"], "capability": a2["capability"], "result": {k: v for k, v in r2["result"].items() if k not in ("validation", "limitations", "contract", "status")}})
    trace["rooms"], trace["additional"] = out_rooms, extra
    if quotes:
        _rec(trace, "orcamento", "automatic", engine={"capability": "construction.coverings.consumption", "contract_version": None},
             evidence=quotes, validation_state="arithmetic_of_declared_prices", note="per-room quote totals from declared prices; no Aurora prices")
        trace["quote"] = quotes
    eng = [s for s in trace["steps"] if s["kind"] == "automatic" and s["evidence"] and isinstance(s["evidence"], dict) and "self_verification" in s["evidence"]]
    ok = all(s["validation_state"] == "experimental_self_verified" for s in eng)
    _rec(trace, "verificacao", "automatic", evidence={"engine_steps": len(eng), "all_self_verified": ok,
                                                       "downstream_allowed": any(s.get("downstream_allowed") for s in eng)},
         validation_state="experimental_self_verified" if ok else "verification_failed",
         note="each engine re-verified its own result; no independent or professional validation; nothing authorised downstream")
    _rec(trace, "relatorio", "automatic", validation_state="generated", note="report_md(trace)")
    return _stop(trace, "completed_exploratory" if ok else "verification_failed")


def report_md(trace):
    L = ["# Relatório ConstruPilot (fluxo v2): EXPERIMENTAL", "", "Estado: **%s**. Nenhum resultado está autorizado para uso a jusante; a confirmação humana não é validação profissional." % trace["status"], "",
         "| Passo | Tipo | Motor | Estado de validação | Evidência | Limitações |", "|---|---|---|---|---|---|"]
    for s in trace["steps"]:
        eng = "%s %s" % (s["engine"]["capability"], s["engine"].get("contract_version") or "") if s["engine"] else "—"
        ev = json.dumps(s["evidence"], ensure_ascii=False)[:160].replace("|", "/") if s["evidence"] is not None else (s.get("note") or "—")
        L.append("| %s | %s | %s | %s | %s | %s |" % (s["step"], s["kind"], eng.strip(), s["validation_state"], ev, "; ".join(s["limitations"][:2])[:160].replace("|", "/") or "—"))
    for h, r in (trace.get("rooms") or {}).items():
        q = r["measurements"]
        L += ["", "## Divisão %s (%s)" % (h, r.get("label")), "- Área de pavimento: %s m²; paredes brutas %s m²; paredes líquidas %s m²" % (q.get("floor_area_m2"), q.get("walls_gross_m2"), q.get("walls_net_m2"))]
        for x in r.get("quantities", []):
            L.append("- %s (%s): %s → com desperdício %s %s; embalagens %s" % (x["id"], x["target"], x["target_quantity"], x["with_waste"], x["unit"], x["packs"]))
    for e in trace.get("additional") or []:
        L.append("- Motor adicional %s (%s): ver trace" % (e["id"], e["capability"]))
    return "\n".join(L) + "\n"
