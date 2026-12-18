"""Aurora Omega experimental pipeline (omega_pipeline.py) and its flag-gated HTTP route. No network, no model.
Run: python -B -m unittest discover -s tests -p 'test_omega_pipeline.py'"""
import copy, json, os, subprocess, sys, tempfile, unittest
from pathlib import Path

import p2_env  # noqa: F401  (temporary AUA_DATA)
import omega_pipeline as op
import capability_catalog as cc

HERE = Path(__file__).resolve().parent
UNIFIED = HERE.parent
REQ = json.loads((UNIFIED.parent / "docs" / "aurora-omega" / "evidence" / "tiling_layout_demo_request.json").read_text(encoding="utf-8"))
CAP = "construction.tiling.layout"
ORG_A, ORG_B = "a1b2c3d4e5f6", "0f0e0d0c0b0a"


def key(scopes=("calc",), **kw):
    return dict({"id": "k1", "scopes": list(scopes), "models": [], "engines": [], "daily_requests": 0}, **kw)


class Pipeline(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(prefix="omega-")
        self.led = op.Ledger(self.d)

    def run_(self, body=None, k=None, org=ORG_A, **kw):
        body = body if body is not None else {"source": "construpilot", "capability": CAP, "input": copy.deepcopy(REQ)}
        return op.run(body, k or key(), org, self.led, licences={}, **kw)

    def test_nine_steps_exploratory_not_authorised(self):
        r = self.run_()
        self.assertEqual([s["step"] for s in r["steps"]], ["receive", "identify", "permissions", "engine", "validate", "compute", "verify", "record"])
        self.assertEqual(r["result_class"], "exploratory", r.get("error"))
        self.assertFalse(r["downstream_allowed"]); self.assertTrue(r["experimental"])
        q = r["result"]["quantities"]
        self.assertEqual((q["layout_pieces"], q["verified"], q["recommended_order"], q["boxes"]), (98, 98, 103, 18))   # same as the gen-2 demo evidence
        self.assertEqual(r["maturity"]["level"], "EXPERIMENTAL")

    def test_ledger_record_has_every_field_and_no_raw_input(self):
        r = self.run_()
        recs = self.led.executions(ORG_A); self.assertEqual(len(recs), 1); e = recs[0]
        for f in ("execution_id", "competence", "capability", "contract_version", "engine", "model", "input_digest", "validation_state",
                  "result_class", "result_digest", "evidence", "consumption", "organisation", "ts", "source"):
            self.assertIn(f, e, f)
        self.assertEqual((e["capability"], e["contract_version"], e["competence"], e["validation_state"]), (CAP, "2.0.0", "areas", "verified"))
        self.assertIsNone(e["model"]); self.assertEqual(e["organisation"], ORG_A); self.assertEqual(e["execution_id"], r["execution_id"])
        raw = (Path(self.d) / "orgs" / ORG_A / "executions.jsonl").read_text()
        for secret_value in ("pilar", '"130"', "outline"):
            self.assertNotIn(secret_value, raw)
        self.assertTrue(e["input_digest"].startswith("hmac-sha256:"))
        self.assertEqual(oct(os.stat(Path(self.d) / "ledger.secret").st_mode & 0o777), "0o600")

    def test_digest_is_keyed(self):
        other = op.Ledger(tempfile.mkdtemp(prefix="omega-"))
        self.assertNotEqual(self.led.digest(REQ), other.digest(REQ))
        self.assertEqual(self.led.digest(REQ), self.led.digest(copy.deepcopy(REQ)))

    def test_missing_data_abstains_with_clarification(self):
        body = {"capability": CAP, "input": {k: v for k, v in REQ.items() if k != "breakage_pct"}}
        r = self.run_(body)
        self.assertEqual(r["result_class"], "abstained"); self.assertNotIn("result", r); self.assertFalse(r["downstream_allowed"])
        self.assertIn("breakage_pct", r["clarification"]["message"]); self.assertIn("breakage_pct", r["clarification"]["required_fields"])

    def test_bad_unit_abstains_by_engine(self):
        body = {"capability": CAP, "input": dict(copy.deepcopy(REQ), joint={"value": "3", "unit": "polegadas"})}
        r = self.run_(body)
        self.assertEqual(r["result_class"], "abstained"); self.assertEqual(r["clarification"]["reason"], "unit_unknown")

    def test_permission_refused_and_recorded(self):
        r = self.run_(k=key(scopes=("chat",)))
        self.assertEqual(r["result_class"], "refused"); self.assertEqual(r["error"]["reason"], "forbidden")
        self.assertEqual(self.led.executions(ORG_A)[0]["result_class"], "refused")

    def test_unknown_capability_and_version_mismatch(self):
        self.assertEqual(self.run_({"capability": "construction.nothing", "input": {}})["error"]["reason"], "unknown_capability")
        r = self.run_({"capability": CAP, "contract_version": "1.0.0", "input": REQ})
        self.assertEqual(r["error"]["reason"], "contract_version_mismatch")

    def test_quota_reuses_key_daily_limit(self):
        k = key(daily_requests=1)
        self.assertEqual(self.run_(k=k)["result_class"], "exploratory")
        r = self.run_(k=k); self.assertEqual(r["error"]["reason"], "quota_exceeded")

    def test_non_authorised_upstream_is_never_chained(self):
        first = self.run_()
        body = {"capability": CAP, "input": REQ, "inputs_from": [first["execution_id"]]}
        r = self.run_(body)
        self.assertEqual(r["result_class"], "refused"); self.assertEqual(r["error"]["reason"], "upstream_not_authorised")

    def test_other_organisation_cannot_reference_or_read(self):
        first = self.run_(org=ORG_A)
        r = self.run_({"capability": CAP, "input": REQ, "inputs_from": [first["execution_id"]]}, org=ORG_B)
        self.assertEqual(r["error"]["reason"], "upstream_not_found")
        self.assertEqual([e["organisation"] for e in self.led.executions(ORG_B)], [ORG_B])
        with self.assertRaises(ValueError): self.led.executions("../" + ORG_A)

    def test_malformed_engine_input_is_refused_and_recorded_not_raised(self):
        for bad in ({"tile": "ab"}, {"holes": 5}):
            r = self.run_({"capability": CAP, "input": dict(copy.deepcopy(REQ), **bad)})
            self.assertEqual((r["result_class"], r["error"]["reason"]), ("refused", "engine_error")); self.assertNotIn("result", r)
        self.assertEqual([e["validation_state"] for e in self.led.executions(ORG_A)], ["engine_error", "engine_error"])

    def test_app_does_not_import_the_pipeline_without_the_flag(self):
        env = dict(os.environ, AUA_DATA=tempfile.mkdtemp(prefix="omega-imp-")); env.pop("AUA_EXPERIMENTAL_API", None)
        out = subprocess.check_output([sys.executable, "-B", "-c", "import sys; sys.path.insert(0, '.'); import app; "
                                       "print(sorted(m for m in ('omega_pipeline', 'construction_math', 'tiling_layout', 'tiling_export', 'consumption', 'evidence', 'knowledge', 'c360_benchmark', 'measurement_rules', 'masonry', 'framing', 'roof', 'plans_dxf', 'c360_flow', 'knowledge_ingest', 'engine_kit', 'earthworks', 'formwork', 'rebar', 'networks', 'openings_schedule', 'plans_dxf_analysis', 'knowledge_store', 'contributions', 'model_sizing', 'c360_flow_v2', 'input_schema', 'grounding', 'plans_ifc') if m in sys.modules))"],
                                      cwd=UNIFIED, env=env, text=True, timeout=60)
        self.assertEqual(out.strip().splitlines()[-1], "[]")

    def test_executions_never_count_as_validation(self):
        for _ in range(3): self.run_()
        self.assertEqual(self.led.validation_ledger(), {})
        self.assertEqual(self.run_()["maturity"]["level"], "EXPERIMENTAL")

    def test_validation_evidence_mechanism_with_temporary_ledger(self):
        # Mechanism only: whether a container run of a deterministic engine counts as 'real engine' is the owner's decision.
        with self.assertRaises(ValueError): self.led.record_validation(CAP, "2.0.0", "", "container", ["t"], True, True, "x")
        self.led.record_validation(CAP, "1.9.0", "abc1234", "container linux py3.13", ["tests/test_omega_tiling_layout.py"], True, True, "executor")
        self.assertEqual(self.run_()["result_class"], "exploratory")        # evidence for another contract version does not count
        self.led.record_validation(CAP, "2.0.0", "abc1234", "container linux py3.13", ["tests/test_omega_tiling_layout.py"], False, True, "executor")
        self.assertEqual(self.run_()["result_class"], "exploratory")        # failed run does not count
        self.led.record_validation(CAP, "2.0.0", "abc1234", "container linux py3.13", ["tests/test_omega_tiling_layout.py"], True, True, "executor")
        r = self.run_()
        self.assertEqual(r["maturity"]["level"], "EXPERIMENTAL")            # contract status EXPERIMENTAL caps it
        c = dict(cc.load()[CAP], status="VALIDATED")
        self.assertEqual(cc.maturity(c, self.led.validation_ledger(), {})["level"], "VALIDATED")
        self.assertEqual(cc.maturity(c, {}, {})["level"], "EXPERIMENTAL")

    def test_no_committed_validation_entries(self):
        self.assertFalse(any((UNIFIED.parent).glob("**/omega/validations.jsonl")), "no validation evidence may be committed")


class HttpRoute(unittest.TestCase):
    """The route exists only with AUA_EXPERIMENTAL_API=1. Each case runs in a fresh interpreter (app reads the flag on import)."""
    CODE = r'''
import json, sys, asyncio, httpx
sys.path.insert(0, ".")
import keystore, app
tok, _ = keystore.create("omega-test", scopes=sys.argv[1].split(","))
body = json.loads(sys.argv[2])
async def go():
    t = httpx.ASGITransport(app=app.app, client=("127.0.0.1", 1))
    async with httpx.AsyncClient(transport=t, base_url="http://gw", timeout=60) as c:
        r = await c.post("/v1/experimental/run", headers={"Authorization": "Bearer " + tok}, json=body)
        print(json.dumps({"status": r.status_code, "body": r.json()}))
asyncio.run(go())
'''

    def call(self, flag, scopes="calc"):
        env = dict(os.environ, AUA_DATA=tempfile.mkdtemp(prefix="omega-http-"), AUA_LOGS=tempfile.mkdtemp(prefix="omega-logs-"))
        env.pop("AUA_EXPERIMENTAL_API", None)
        if flag: env["AUA_EXPERIMENTAL_API"] = "1"
        body = json.dumps({"source": "construpilot", "capability": CAP, "input": REQ})
        out = subprocess.check_output([sys.executable, "-B", "-c", self.CODE, scopes, body], cwd=UNIFIED, env=env, text=True, timeout=120)
        return json.loads(out.strip().splitlines()[-1])

    def test_off_by_default_is_404(self):
        self.assertEqual(self.call(False)["status"], 404)

    def test_on_runs_and_needs_calc_scope(self):
        r = self.call(True)
        self.assertEqual(r["status"], 200, r); self.assertEqual(r["body"]["result_class"], "exploratory"); self.assertFalse(r["body"]["downstream_allowed"])
        self.assertEqual(self.call(True, scopes="chat")["status"], 403)


if __name__ == "__main__":
    unittest.main()
