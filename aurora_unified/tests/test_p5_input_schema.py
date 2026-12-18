"""Protocol v2: machine-readable input schemas of the engine contracts must not drift from the engines.
  - every schema uses only the supported subset (input_schema.check_schema);
  - NO false rejection: every input an engine accepts (tool-use gold inputs and deterministic benchmark inputs) validates;
  - every argument set recorded in the Phase IV tool-use run (results_p4) that the pipeline refused gets at least one
    path-level error from the schema, so a repair turn can name the field.
The schema never decides acceptance (the engine does); these tests only keep the two consistent.
Run: python -B -m unittest discover -s aurora_unified/tests -p 'test_p5_*.py'"""
import json, re, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "aurora_unified"))
import capability_catalog as cc  # noqa: E402
import input_schema as isc  # noqa: E402
import omega_pipeline as op  # noqa: E402

TOOLUSE = ROOT / "docs" / "construction-360" / "model_eval" / "tooluse"
BENCH = ROOT / "docs" / "construction-360" / "benchmark"
# cross-field rules (relations between two fields) are left to the engine, whose refusal names the field
CROSS_FIELD = {"unit_mismatch"}
KEY = {"id": "schema-test", "scopes": ["calc"], "models": [], "engines": [], "daily_requests": 0}


def schemas():
    return {cap: c["input_schema"] for cap, c in cc.load().items() if "input_schema" in c}


def run(cap, inp):
    return op.run({"source": "eval", "capability": cap, "input": inp}, KEY, "e0a1b2c3d4e5", op.Ledger(tempfile.mkdtemp(prefix="p5-")), licences={})


def accepted_inputs(caps):
    out = []
    d = json.loads((TOOLUSE / "cases.tooluse.v1.json").read_text(encoding="utf-8"))
    out += [("tooluse:" + c["id"], c["expect"]["tool"], c["gold_input"]) for c in d["cases"] if "gold_input" in c]
    for f in ("cases.v0.json", "cases.p3.json"):
        b = json.loads((BENCH / f).read_text(encoding="utf-8"))
        out += [("%s:%s" % (f, c["id"]), c["capability"], c["input"]) for c in b["cases"] if c.get("capability") in caps]
    return [(n, cap, inp) for n, cap, inp in out if cap in caps]


def first_json(t):
    t = re.sub(r"<think>.*?</think>", "", t or "", flags=re.S); t = re.sub(r"```(?:json)?", "", t)
    for i, ch in enumerate(t):
        if ch == "{":
            depth = 0
            for j in range(i, len(t)):
                depth += t[j] == "{"; depth -= t[j] == "}"
                if depth == 0:
                    try: return json.loads(t[i:j + 1])
                    except ValueError: break
    return None


class InputSchemaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.S = schemas()

    def test_six_tool_contracts_have_valid_schemas(self):
        want = {"construction.room.measurements", "construction.formwork.contact_area", "construction.openings.schedule",
                "construction.earthworks.volumes", "construction.roof.planes", "construction.quote.totals"}
        self.assertTrue(want <= set(self.S), sorted(want - set(self.S)))
        for cap, s in self.S.items(): self.assertTrue(isc.check_schema(s), cap)

    def test_unsupported_keyword_is_refused_loudly(self):
        with self.assertRaises(isc.SchemaError): isc.check_schema({"type": "object", "if": {}})
        with self.assertRaises(isc.SchemaError): isc.check_schema({"$ref": "#/$defs/nope"})
        with self.assertRaises(isc.SchemaError): isc.check_schema({"type": "object", "additionalProperties": {"type": "string"}})

    def test_no_false_rejection_on_inputs_the_engines_accept(self):
        rows = accepted_inputs(set(self.S)); checked = 0
        self.assertGreaterEqual(len(rows), 20)
        for name, cap, inp in rows:
            r = run(cap, inp)
            if r["result_class"] != "exploratory": continue          # only inputs the engine actually accepts
            checked += 1
            errs = isc.validate(inp, self.S[cap])
            self.assertEqual(errs, [], "%s (%s): schema rejects an input the engine accepts: %s" % (name, cap, errs[:3]))
        self.assertGreaterEqual(checked, 20)

    def test_no_false_rejection_on_recorded_model_calls(self):
        """Every distinct call a real model made (results_p4 + results_v2, first turn and repairs) that the engine accepted
        must validate. Found 2026-12-05: 8 accepted calls (13 field errors) with "source" as plain text were rejected by the schema (the
        engine classes them 'unverified'); the schema now accepts that, and this keeps the corpus covered."""
        seen, checked = set(), 0
        files = sorted((TOOLUSE / "results_p4").glob("*.gguf.json")) + sorted((TOOLUSE / "results_v2").glob("*/*.gguf.json"))
        for f in files:
            for g in json.loads(f.read_text(encoding="utf-8")):
                for k in ("raw", "repair_raw", "first_raw", "grounding_raw"):
                    call = first_json(g.get(k))
                    if not isinstance(call, dict) or call.get("tool") not in self.S or not isinstance(call.get("arguments"), dict): continue
                    key = json.dumps(call, sort_keys=True)
                    if key in seen: continue
                    seen.add(key)
                    if run(call["tool"], call["arguments"])["result_class"] != "exploratory": continue
                    checked += 1
                    errs = isc.validate(call["arguments"], self.S[call["tool"]])
                    self.assertEqual(errs, [], "%s %s: schema rejects a call the engine accepts: %s" % (f.parent.name, g["case"], errs[:3]))
        self.assertGreaterEqual(checked, 50)

    def test_refused_phase4_arguments_get_path_level_errors(self):
        n = missed = 0
        for f in sorted((TOOLUSE / "results_p4").glob("*.gguf.json")):
            for g in json.loads(f.read_text(encoding="utf-8")):
                if g.get("tool") not in self.S or g.get("args_contract_ok") is not False: continue
                call = first_json(g.get("raw"))
                if not isinstance(call, dict) or not isinstance(call.get("arguments"), dict): continue
                args = call["arguments"]
                if run(g["tool"], args)["result_class"] == "exploratory": continue
                r = run(g["tool"], args); reason = (r.get("clarification") or r.get("error") or {}).get("reason")
                errs = isc.validate(args, self.S[g["tool"]]); n += 1
                if not errs:                                  # only a cross-field rule the schema cannot express may be missed
                    self.assertIn(reason, CROSS_FIELD, "%s %s: refused (%s) but the schema finds nothing: %s" % (f.name, g["case"], reason, json.dumps(args)[:300]))
                    missed += 1
                self.assertTrue(all(e["path"].startswith("$.") or e["path"] == "$" for e in errs))
        self.assertGreaterEqual(n, 15)
        self.assertLessEqual(missed, 1)                       # measured 2026-12-04: 19 of 20 refusals explained field by field

    def test_error_names_the_exact_field(self):
        s = self.S["construction.room.measurements"]
        e = isc.validate({"floor": "4 m por 5 m", "height": {"value": "2.6", "unit": "m"}}, s)
        self.assertEqual([(x["path"], x["code"]) for x in e], [("$.floor", "wrong_type")])
        e = isc.validate({"floor": {"unit": "m", "outline": [["0", "0"], ["4", "0"], ["4", "5"], ["0", "5"]]}, "height": {"value": 2.6, "unit": "m"}}, s)
        self.assertEqual([x["path"] for x in e], ["$.height.value"])
        e = isc.validate({"floor": {"unit": "m", "outline": [["0", "0"], ["4", "0"], ["4", "5"], ["0", "5"]]}}, s)
        self.assertEqual([(x["path"], x["code"]) for x in e], [("$.height", "missing")])


if __name__ == "__main__":
    unittest.main()
