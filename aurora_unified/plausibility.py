"""Validation levels for construction calculations (Gate A plausibility decision). Stdlib only.

Five levels are kept apart so that an unusual dimension is never reported as a mathematical error:
  A. mathematical   - finite decimal, not a boolean, sign/zero rules            -> reject (400) when it fails
  B. dimensional    - the value has the physical dimension of its role          -> reject / abstain when it fails
     (typed endpoints: fixed by the field name; free text: units.py + calc_inputs.py)
  C. technical plausibility - per-domain/material/element HEURISTIC bands       -> structured WARNING, never an error on a
     typed endpoint; free text asks for explicit confirmation (it cannot tell a unit slip from an unusual value)
  D. regulatory conformity  - not assessed by Aurora                            -> always "not_assessed"
  E. professional approval  - not given by Aurora                               -> always "not_assessed"
The hard reject bounds of the typed endpoint are NOT plausibility: they are the Core engine contract
(server/lab_v6.py ConcreteIn: area <= 1e9 m2, thickness <= 1e5 cm, extra <= 1000 %, <= 6 decimal places), unchanged
since before Phase 2 and still enforced by the Core itself.

Every band below is an Aurora heuristic, NOT a standard (no EN/NP/LNEC table is encoded). Rules are looked up from the
most specific (material + element) to the generic one; they are data, so new domains add rows, not code.
"""
import json, os
from decimal import Decimal, Inexact, Rounded, localcontext

BASIS = "Aurora heuristic band (not a standard or regulation)"

# (rule_id, material, element|None, quantity, low, high, rationale)
RULES = [
    ("concrete.layer.thickness", "concrete", None, "thickness_m", "0.03", "3.00",
     "Generic cast concrete layer: thinner than 3 cm is unusual unless it is a screed/topping; thicker than 3 m is unusual for a slab or raft. Typical cause of a value outside: mm/cm/m slip."),
    ("concrete.screed.thickness", "concrete", "screed", "thickness_m", "0.005", "0.10",
     "Screed / levelling / topping layer: from 5 mm to 10 cm."),
    ("concrete.area", "concrete", None, "area_m2", "0.01", "200000",
     "Single element area: above 20 ha is unusual for one pour or one element."),
    ("concrete.length", "concrete", None, "length_m", "0.01", "2000", "Single element length."),
    ("concrete.width", "concrete", None, "width_m", "0.01", "2000", "Single element width."),
    ("concrete.waste", "concrete", None, "waste_pct", "0", "25",
     "Waste/overbreak allowance: usually below 10 %; above 25 % deserves a check (it is still computed on typed input)."),
]
ELEMENTS = {"slab", "raft", "wall", "floor", "footing", "screed", "beam", "column"}
_ENV_KEYS = {"area_m2": "concrete.area", "thickness_m": "concrete.layer.thickness", "length_m": "concrete.length",
             "width_m": "concrete.width", "waste_pct": "concrete.waste"}


def _rules():
    """RULES with the generic bands optionally overridden by AUA_CALC_LIMITS (kept from Gate A for compatibility)."""
    over = {}
    try:
        for k, v in json.loads(os.environ.get("AUA_CALC_LIMITS", "{}")).items():
            if k in _ENV_KEYS: over[_ENV_KEYS[k]] = (str(v[0]), str(v[1]))
    except (ValueError, TypeError, AttributeError, IndexError, KeyError): pass
    return [(rid, mat, el, q, *over.get(rid, (lo, hi)), why) for rid, mat, el, q, lo, hi, why in RULES]


def rule_for(quantity, element=None, material="concrete"):
    cands = [r for r in _rules() if r[1] == material and r[3] == quantity]
    specific = [r for r in cands if element and r[2] == element]
    generic = [r for r in cands if r[2] is None]
    r = (specific or generic or [None])[0]
    if r is None: return None
    rid, mat, el, q, lo, hi, why = r
    return {"rule_id": rid, "material": mat, "element": el, "quantity": q, "low": Decimal(lo), "high": Decimal(hi), "rationale": why}


def assess(values, element=None, material="concrete"):
    """values: {quantity: Decimal (SI / %)} -> list of structured warnings (empty = within every band)."""
    out = []
    for q, v in values.items():
        r = rule_for(q, element, material)
        if r is None or r["low"] <= v <= r["high"]: continue
        out.append({"code": "unusual_value", "level": "technical_plausibility", "quantity": q, "value": str(v),
                    "expected_range": [str(r["low"]), str(r["high"])], "rule_id": r["rule_id"], "element": r["element"],
                    "basis": BASIS, "rationale": r["rationale"],
                    "message": "%s = %s fora da faixa habitual [%s, %s] (%s); o valor é matematicamente válido." % (q, v, r["low"], r["high"], r["rule_id"])})
    return out


def exact_concrete_volume(area_m2, thickness_cm, extra_percent):
    """Same formula as server/compute.py under the default 28-digit context; tells whether the Core result is exact."""
    with localcontext() as ctx:
        ctx.prec = 28; ctx.clear_flags()
        base = area_m2 * thickness_cm / Decimal("100")
        _ = base * (1 + extra_percent / Decimal("100"))
        return not (ctx.flags[Inexact] or ctx.flags[Rounded])


def levels(plaus_warnings, exact=True):
    return {"mathematical": "passed", "dimensional": "passed", "engine_contract": "passed",
            "technical_plausibility": "warnings" if plaus_warnings else "passed",
            "numerical_exactness": "exact" if exact else "rounded_28_significant_digits",
            "regulatory_conformity": "not_assessed", "professional_approval": "not_assessed"}
