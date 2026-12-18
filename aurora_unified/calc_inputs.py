"""Deterministic resolution and validation of concrete-volume inputs from free text (finding F02). Stdlib only.

A result may be labelled deterministic only when EVERY input has: a parsed value (Decimal), an explicit unit, the expected
physical dimension, a semantic role bound by a keyword (or, for the single area, by being the only area-dimension
quantity), a compatible construction element, its origin (span + exact text) and an exact conversion. Anything else
abstains with a question; no unit, role or value is ever guessed.

Plausibility bands live in plausibility.py (per material/element, Aurora heuristics, not norms). On free text an
input outside its band ABSTAINS with "out_of_range" and asks for confirmation, because text cannot tell a unit slip
(18 mm written, 18 cm meant) from an unusual value; confirm_out_of_range lifts ONLY that check, never a unit, dimension,
role or ambiguity failure. AUA_CALC_LIMITS still overrides the generic bands.
"""
import json, os, re as _re
from decimal import Decimal
import plausibility, units

def limits(element=None):
    """Generic (or element-specific) band per quantity, from plausibility.RULES."""
    return {q: (r["low"], r["high"]) for q in ("area_m2", "thickness_m", "length_m", "width_m", "waste_pct")
            for r in [plausibility.rule_for(q, element)] if r}


AREA_TIMES_THICKNESS = {"slab", "raft", "floor", "wall", "footing", "screed"}     # elements whose volume is area x thickness
ROLE_LABEL = {"area": "área", "thickness": "espessura", "length": "comprimento", "width": "largura", "height": "altura",
              "volume": "volume", "waste": "desperdício"}


def _abstain(code, message, **extra):
    return {"ok": False, "reason": code, "message": message, **extra}


def _prov(q, si_value, si_unit, role=None, source=None):
    factor = units.UNITS[q["unit"]][1]
    return {"role": role or q["role"], "role_source": source or q["role_source"], "text": q["text"], "span": q["span"],
            "value": str(q["value"]), "unit": q["unit"], "dimension": q["dimension"],
            "si_value": str(si_value), "si_unit": si_unit,
            "conversion": "%s %s × %s = %s %s" % (q["value"], q["unit"], factor, si_value, si_unit)}


def check_range(name, value, confirm=False, element=None):
    w = plausibility.assess({name: value}, element)
    if not w or confirm: return None
    return "%s fora da faixa habitual [%s, %s] (%s, heurística Aurora)" % (name, w[0]["expected_range"][0], w[0]["expected_range"][1], w[0]["rule_id"])


def screen_numbers(text):
    """Number-level F02 checks shared by every concrete reader (also the written-dimensions reader merged from PR #3):
    ambiguous or unreadable numbers, ranges, negatives and more than one element abstain. -> abstention dict or None."""
    for q in units.quantities(text):
        if q["status"] == "ambiguous":
            return _abstain("ambiguous_number", "O número «%s» é ambíguo (milhares ou decimal?). Escreva, por exemplo, 1240 ou 1,24." % q["text"], quantity=units.public(q))
        if q["status"] != "ok":
            return _abstain("invalid_number", "Não consigo ler o número «%s»." % q["text"], quantity=units.public(q))
        if q["range"]:
            return _abstain("range_value", "«%s» faz parte de um intervalo; indique um único valor." % q["text"], quantity=units.public(q))
        if q["value"] < 0:
            return _abstain("negative_value", "Valor negativo não é válido para dimensões: «%s»." % q["text"], quantity=units.public(q))
    els = units.elements(text)
    if len(els) > 1:
        return _abstain("ambiguous_element", "O texto refere vários elementos (%s); calcule um de cada vez." % ", ".join(els))
    return None


def resolve_concrete(text, confirm_out_of_range=False):
    """-> {'ok': True, 'inputs': {area_m2, thickness_cm, extra_percent}, 'provenance': [...], ...} or an abstention."""
    qs = units.quantities(text)
    if not qs: return _abstain("missing_inputs", "Faltam dados: indique a área (ex.: 240 m²) e a espessura com unidade (ex.: 18 cm).")
    for q in qs:
        if q["status"] == "ambiguous":
            return _abstain("ambiguous_number", "O número «%s» é ambíguo (milhares ou decimal?). Escreva, por exemplo, 1240 ou 1,24." % q["text"], quantity=units.public(q))
        if q["status"] != "ok":
            return _abstain("invalid_number", "Não consigo ler o número «%s»." % q["text"], quantity=units.public(q))
        if q["range"]:
            return _abstain("range_value", "«%s» faz parte de um intervalo; indique um único valor." % q["text"], quantity=units.public(q))
        if q["value"] < 0:
            return _abstain("negative_value", "Valor negativo não é válido para dimensões: «%s»." % q["text"], quantity=units.public(q))
        if q["role"] and not q["unit"]:
            return _abstain("missing_unit", "Indique a unidade de %s («%s»): mm, cm ou m." % (ROLE_LABEL[q["role"]], q["text"]), quantity=units.public(q))
        if q["role"] and q["dimension"] != units.ROLE_DIM[q["role"]]:
            return _abstain("wrong_dimension", "A unidade de «%s» não corresponde a %s." % (q["text"], ROLE_LABEL[q["role"]]), quantity=units.public(q))
    by_role = {}
    for q in qs:
        if q["role"]: by_role.setdefault(q["role"], []).append(q)
    unbound = [q for q in qs if not q["role"]]
    area_dim = [q for q in unbound if q["dimension"] == "L2"]
    # 17/12 (fusão, compatibilidade com a produção): «5 m por 4 m», «5 x 4 m», «5 m × 4 m» = comprimento × largura,
    # só quando são duas medidas lineares seguidas e ligadas por «por/x/×/sobre/by/par»; e, num elemento área × espessura,
    # uma única medida linear que sobre depois disso é a espessura («laje de 5 m por 4 m com 20 cm»).
    lin = [q for q in unbound if q["dimension"] == "L"]
    if "length" not in by_role and "width" not in by_role and "area" not in by_role and len(lin) >= 2:
        a, b = lin[0], lin[1]
        if _re.fullmatch(r"\s*(por|x|×|\*|sobre|by|par)\s*", text[a["span"][1]:b["span"][0]], _re.I):
            a["role"], a["role_source"] = "length", "pattern_AxB"; b["role"], b["role_source"] = "width", "pattern_AxB"
            by_role["length"] = [a]; by_role["width"] = [b]; unbound.remove(a); unbound.remove(b)
            els0 = units.elements(text)
            rest = [q for q in unbound if q["dimension"] == "L"]
            if "thickness" not in by_role and len(rest) == 1 and len(els0) == 1 and els0[0] in AREA_TIMES_THICKNESS:
                q = rest[0]; q["role"], q["role_source"] = "thickness", "remaining_dimension"
                by_role["thickness"] = [q]; unbound.remove(q)
    if "area" not in by_role and len(area_dim) == 1:          # the only area-dimension quantity can only be the area
        q = area_dim[0]; q["role"], q["role_source"] = "area", "dimension_unique"
        by_role["area"] = [q]; unbound.remove(q)
    if unbound:
        q = unbound[0]
        return _abstain("unexplained_quantity", "Não sei o que representa «%s». Indique-o com o seu nome (ex.: «área 240 m²», «espessura 18 cm»)." % q["text"], quantity=units.public(q))
    for role, lst in by_role.items():
        if len(lst) > 1:
            return _abstain("ambiguous_role", "Há mais do que um valor para %s: %s." % (ROLE_LABEL[role], ", ".join("«%s»" % x["text"] for x in lst)))
    extra_roles = set(by_role) - {"area", "thickness", "length", "width", "waste"}
    if extra_roles:
        r = sorted(extra_roles)[0]
        return _abstain("unexpected_quantity", "O valor de %s («%s») não entra no cálculo de área × espessura; retire-o ou reformule." % (ROLE_LABEL[r], by_role[r][0]["text"]))
    els = units.elements(text)
    if len(els) > 1:
        return _abstain("ambiguous_element", "O texto refere vários elementos (%s); calcule um de cada vez." % ", ".join(els))
    if els and els[0] not in AREA_TIMES_THICKNESS:
        return _abstain("unsupported_element", "O volume de %s não é área × espessura; este motor não o calcula." % els[0])
    if "thickness" not in by_role:
        return _abstain("missing_inputs", "Falta a espessura com unidade (ex.: «espessura 18 cm»).")
    prov = []
    if "area" in by_role:
        if "length" in by_role or "width" in by_role:
            return _abstain("overspecified", "Indique a área OU o comprimento e a largura, não ambos.")
        qa = by_role["area"][0]; area, _ = units.to_si(qa["value"], qa["unit"]); prov.append(_prov(qa, area, "m2"))
    elif "length" in by_role and "width" in by_role:
        ql, qw = by_role["length"][0], by_role["width"][0]
        lm, _ = units.to_si(ql["value"], ql["unit"]); wm, _ = units.to_si(qw["value"], qw["unit"])
        for name, v in (("length_m", lm), ("width_m", wm)):
            bad = check_range(name, v, confirm_out_of_range, els[0] if els else None)
            if bad: return _abstain("out_of_range", bad + "; confirme o valor.", value=str(v))
        prov += [_prov(ql, lm, "m"), _prov(qw, wm, "m")]
        area = lm * wm
        prov.append({"role": "area", "role_source": "derived", "derivation": "%s m × %s m = %s m2" % (lm, wm, area), "si_value": str(area), "si_unit": "m2"})
    else:
        return _abstain("missing_inputs", "Falta a área (ex.: «área 240 m²») ou o comprimento e a largura.")
    qt = by_role["thickness"][0]; th_m, _ = units.to_si(qt["value"], qt["unit"]); prov.append(_prov(qt, th_m, "m"))
    extra = Decimal(0)
    if "waste" in by_role:
        qw = by_role["waste"][0]; extra = qw["value"]; prov.append(_prov(qw, extra, "%"))
    else:
        prov.append({"role": "waste", "role_source": "absent", "si_value": "0", "si_unit": "%", "note": "não indicado no texto; assumido 0 %"})
    for name, v in (("area_m2", area), ("thickness_m", th_m), ("waste_pct", extra)):
        bad = check_range(name, v, confirm_out_of_range, els[0] if els else None)
        if bad: return _abstain("out_of_range", bad + "; confirme o valor (é frequente trocar mm, cm e m).", value=str(v))
    return {"ok": True, "inputs": {"area_m2": area, "thickness_cm": th_m * 100, "extra_percent": extra},
            "provenance": prov, "element": els[0] if els else None, "out_of_range_confirmed": bool(confirm_out_of_range)}


LLM_SCHEMA = ('Return {"area": {"value": string, "unit": string} | null, "thickness": {...} | null, "length": {...} | null, '
              '"width": {...} | null, "waste": {"value": string, "unit": "%"} | null}. Copy each value and unit exactly as written in the text '
              '(do not convert units, do not compute, do not infer missing values; use null when absent).')


def llm_agrees(obj, resolved):
    """Compare the LLM reading with the deterministic one AS WRITTEN (value and unit, before any conversion).
    -> (bool, [mismatch descriptions])."""
    if not isinstance(obj, dict): return False, ["resposta do modelo não é um objeto JSON"]
    det = {p["role"]: p for p in resolved["provenance"] if "unit" in p}
    issues = []
    # 17/12 (fusão): medidas lidas pelo padrão «A m por B m (com C cm)». O modelo pode trocar comprimento e largura, dar
    # já a área (A×B) ou não ligar a espessura sem palavra; o leitor determinístico é que decide, aqui só se aceita isso.
    pad = {r for r, p in det.items() if p.get("role_source") in ("pattern_AxB", "remaining_dimension")}
    if pad:
        obj = dict(obj)
        if {"length", "width"} <= pad:
            gl, gw = obj.get("length"), obj.get("width")
            if isinstance(gl, dict) and isinstance(gw, dict) and str(gl.get("value")) == det["width"]["value"] and str(gw.get("value")) == det["length"]["value"]:
                obj["length"], obj["width"] = gw, gl
            ga = obj.get("area")
            if isinstance(ga, dict) and not isinstance(gl, dict):
                obj["length"], obj["width"] = {"value": det["length"]["value"], "unit": det["length"]["unit"]}, {"value": det["width"]["value"], "unit": det["width"]["unit"]}
            if isinstance(obj.get("area"), dict) and "area" not in det: obj["area"] = None
        if "thickness" in pad and obj.get("thickness") in (None, {}, ""):
            obj["thickness"] = {"value": det["thickness"]["value"], "unit": det["thickness"]["unit"]}
    for role in ("area", "thickness", "length", "width", "waste"):
        got, want = obj.get(role), det.get(role)
        if want is None:
            if got not in (None, {}, "") and not (role == "waste" and isinstance(got, dict) and str(got.get("value")) in ("0", "0.0")):
                issues.append("%s: o modelo indicou um valor que não consta do texto" % role)
            continue
        if not isinstance(got, dict):
            issues.append("%s: o modelo não indicou valor e unidade" % role); continue
        v, st = units.parse_number(str(got.get("value", "")).strip())
        u = units.canon_unit(str(got.get("unit", "")))
        if role in pad and st == "ok" and u and u != want["unit"]:
            try:                                        # medida por padrão: aceita a mesma grandeza noutra unidade (20 cm = 0,20 m)
                if units.to_si(v, u) == units.to_si(Decimal(want["value"]), want["unit"]): continue
            except Exception: pass
        if st != "ok" or v != Decimal(want["value"]) or u != want["unit"]:
            issues.append("%s: modelo leu %r %r, texto diz %s %s" % (role, got.get("value"), got.get("unit"), want["value"], want["unit"]))
    return not issues, issues
