"""Model registry + capability catalogue (Omega phase III increment). Offline: no network, no model, no Ollama.
Run: python -m unittest discover -s aurora_unified/tests -p 'test_omega_*.py'"""
import copy, json, os, sys, tempfile, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import capability_catalog as cc
import model_registry as mr

CAT = {  # a small catalogue fixture: the registries read licence state, they never store it
    "granite-3.3-2b-instruct": {"state": "COMMERCIAL_CONDITIONAL", "approval": None, "conditions": []},
    "qwen3-4b-instruct-2507": {"state": "COMMERCIAL_CONDITIONAL", "approval": "DOC-TEST-1", "conditions": []},
    "bge-m3": {"state": "COMMERCIAL_APPROVED", "approval": None, "conditions": []},
    "qwen3-vl-4b-instruct": {"state": "LEGAL_REVIEW_REQUIRED", "approval": None, "conditions": []},
    "granite-3.3-8b-instruct": {"state": "RESEARCH_ONLY", "approval": None, "conditions": []},
}
BIG = {"ram_mb": 16384, "vram_mb": 0, "gpu": False}
FIXTURE_APPROVED = ("qwen3-4b-instruct-2507-q4km", "bge-m3")   # test fixture only: no shipped model is approved


def approved_models():
    """Shipped entries with the fixture's model-level commercial approval (Phase IV: licence state AND model approval)."""
    ms = mr.load()
    for mid in FIXTURE_APPROVED: ms[mid] = dict(ms[mid], approval_state="APPROVED_COMMERCIAL", approval={"document": "DOC-TEST-MODEL"})
    return ms


class ModelEntries(unittest.TestCase):
    def test_shipped_entries_valid_and_licence_not_copied(self):
        ms = mr.load()
        self.assertGreaterEqual(len(ms), 6)
        for m in ms.values():
            self.assertNotIn("licence", json.dumps(m).lower().replace("licence state is not stored", ""), m["id"])
            self.assertIn(m["hardware"]["basis"], ("measured", "estimate_from_file_size", "vendor_card"))

    def test_shipped_catalog_ids_exist_when_catalogue_present(self):
        cat = mr.catalogue()
        if not cat: self.skipTest("Omega catalogue not on this branch yet (fail-closed: every model ineligible)")
        for m in mr.load().values(): self.assertIn(m["catalog_id"], cat, m["id"])

    def test_invalid_entries_refused(self):
        good = mr.load()["bge-m3"]
        for patch in ({"runtime": "docker"}, {"capabilities": ["telepathy"]}, {"capabilities": []}, {"origin": "PRODUCTION"},
                      {"hardware": {"ram_mb": -1, "vram_mb": 0, "gpu_required": False, "basis": "measured"}},
                      {"hardware": {"ram_mb": 1, "vram_mb": 0, "gpu_required": False}}):
            with self.assertRaises(mr.RegistryError, msg=patch): mr.validate(dict(copy.deepcopy(good), **patch))

    def test_new_model_is_data_only(self):
        ms = approved_models(); new = dict(copy.deepcopy(ms["bge-m3"]), id="bge-m3-copy")
        ms["bge-m3-copy"] = mr.validate(new)
        r = mr.select(ms, "embeddings", "commercial", BIG, CAT)
        self.assertEqual({x["id"] for x in r["ranked"]}, {"bge-m3", "bge-m3-copy"})


class Licences(unittest.TestCase):
    def setUp(self): self.ms = approved_models()

    def test_gate(self):
        g = lambda mid, p: mr.licence_gate(self.ms[mid], CAT, p)[0]
        self.assertFalse(g("granite-3.3-2b", "commercial"))        # conditional, no documentary approval
        self.assertTrue(g("granite-3.3-2b", "internal"))
        self.assertTrue(g("qwen3-4b-instruct-2507-q4km", "commercial"))   # conditional WITH approval document
        self.assertTrue(g("bge-m3", "commercial"))
        for p in mr.PURPOSES: self.assertFalse(g("qwen3-vl-4b-instruct-q4km", p))   # legal review: never
        self.assertFalse(g("granite-3.3-8b", "commercial")); self.assertTrue(g("granite-3.3-8b", "research"))
        self.assertFalse(g("qwen2.5-coder-7b", "internal"))        # not in this catalogue -> unknown -> fail closed
        with self.assertRaises(mr.RegistryError): g("bge-m3", "production")

    def test_missing_catalogue_fails_closed(self):
        for m in self.ms.values(): self.assertFalse(mr.licence_gate(m, {}, "commercial")[0])

    def test_pre_existing_aliases_reported_not_blocked(self):
        st = {s["id"]: s for s in mr.status(self.ms, CAT)}
        self.assertFalse(st["granite-3.3-2b"]["commercial_eligible"])
        self.assertIn("not enforced", st["granite-3.3-2b"]["note"])
        self.assertEqual(st["granite-3.3-2b"]["aliases"], ["aurora-fast"])


class PhaseIVModelFields(unittest.TestCase):
    def test_shipped_models_not_approved_and_named_aurora(self):
        for m in mr.load().values():
            self.assertEqual(m["approval_state"], "NOT_REVIEWED"); self.assertTrue(m["aurora_identity"]["public_name"].startswith("Aurora "))
            self.assertIsNone(m["metrics"]["measured"])                       # no benchmark run: nothing invented

    def test_commercial_needs_model_approval_even_with_licence(self):
        ms = mr.load()
        ok, why = mr.licence_gate(ms["bge-m3"], CAT, "commercial")            # catalogue says COMMERCIAL_APPROVED
        self.assertFalse(ok); self.assertIn("approval_state", why)
        self.assertTrue(mr.licence_gate(ms["bge-m3"], CAT, "internal")[0])

    def test_field_validation(self):
        good = mr.load()["bge-m3"]
        for patch in ({"aurora_identity": {"public_name": "BGE"}}, {"approval_state": "OK"}, {"approval_state": "APPROVED_COMMERCIAL"},
                      {"scopes": ["admin"]}, {"limits": {"basis": "guess"}}, {"metrics": {"measured": {"tokens_per_s": 50}}}):
            with self.assertRaises(mr.RegistryError, msg=patch): mr.validate(dict(copy.deepcopy(good), **patch))

    def test_attribution_keeps_third_party_authorship(self):
        ms = mr.load()
        ents = {"bge-m3": {"name": "BGE-M3 (aurora-embed-m3)", "organization": "BAAI", "licenses": {"weights": {"declared": "MIT"}}}}
        a = mr.attribution(ms["bge-m3"], ents)
        self.assertIn("BGE-M3", a); self.assertIn("BAAI", a); self.assertIn("não é autora", a); self.assertNotIn("aurora-embed-m3", a)
        self.assertIsNone(mr.attribution(ms["granite-3.3-2b"], ents))         # unknown provenance -> no public line

    def test_new_commercial_activation_blocked_without_document(self):
        with tempfile.TemporaryDirectory() as d:
            log = mr.ActivationLog(Path(d) / "act.jsonl")
            with self.assertRaises(mr.RegistryError): log.activate_commercial("aurora-embed-m3", "bge-m3", "op", "test", mr.load(), CAT)
            self.assertEqual(log.events(), [])
            ev = log.activate_commercial("aurora-embed-m3", "bge-m3", "op", "test", approved_models(), CAT)
            self.assertEqual(ev["model"], "bge-m3")

    def test_llama_cpp_and_vllm_adapters_probe_only(self):
        m = dict(mr.load()["bge-m3"], runtime="llama_cpp", runtime_ref="bge-m3-q8.gguf", version={"digest": "ab" * 32})
        self.assertIsNone(mr.probe(m, {})["present"])
        self.assertFalse(mr.probe(m, {"gguf_files": [{"name": "bge-m3-q8.gguf", "sha256": "cd" * 32}]})["present"])
        self.assertTrue(mr.probe(m, {"gguf_files": [{"name": "bge-m3-q8.gguf", "sha256": "ab" * 32}]})["present"])
        v = dict(m, runtime="vllm", runtime_ref="BAAI/bge-m3")
        self.assertTrue(mr.probe(v, {"vllm": {"models": [{"id": "BAAI/bge-m3"}]}})["present"])
        self.assertFalse(mr.probe(v, {"vllm": {"models": []}})["present"])


class Selection(unittest.TestCase):
    def setUp(self): self.ms = approved_models()

    def test_commercial_chat_picks_only_eligible(self):
        r = mr.select(self.ms, "chat", "commercial", BIG, CAT)
        self.assertEqual(r["chosen"], "qwen3-4b-instruct-2507-q4km")
        rej = {x["id"]: x["reasons"] for x in r["rejected"]}
        self.assertIn("granite-3.3-2b", rej); self.assertIn("granite-3.3-8b", rej)

    def test_hardware_filters(self):
        r = mr.select(self.ms, "chat", "internal", {"ram_mb": 2500, "vram_mb": 0, "gpu": False}, CAT)
        self.assertEqual(r["chosen"], "granite-3.3-2b")              # the 4B model needs more than 2500 MB (estimate)
        self.assertIsNone(mr.select(self.ms, "chat", "internal", {"ram_mb": 100, "gpu": False}, CAT)["chosen"])
        gpu = dict(self.ms, big=dict(copy.deepcopy(self.ms["bge-m3"]), id="big", hardware={"ram_mb": 1, "vram_mb": 24000, "gpu_required": True, "basis": "vendor_card"}))
        self.assertIn("needs a GPU", {x["id"]: x["reasons"] for x in mr.select(gpu, "embeddings", "commercial", BIG, CAT)["rejected"]}["big"])

    def test_no_invented_quality_score(self):
        for m in mr.load().values(): self.assertNotIn("quality_rank", m)
        r = mr.select(self.ms, "chat", "internal", BIG, CAT)
        self.assertEqual(r["chosen"], "granite-3.3-2b")             # eligible + smallest RAM estimate, not a guessed "better" model

    def test_deterministic_and_pure(self):
        a = mr.select(self.ms, "chat", "internal", BIG, CAT); b = mr.select(copy.deepcopy(self.ms), "chat", "internal", BIG, copy.deepcopy(CAT))
        self.assertEqual(a, b)

    def test_installed_preferred_and_absent_rejected(self):
        inv = {"ollama": {"models": [{"name": "granite3.3:2b", "digest": self.ms["granite-3.3-2b"]["version"]["digest"]}]}}
        r = mr.select(self.ms, "chat", "internal", BIG, CAT, inventory=inv)
        self.assertEqual(r["chosen"], "granite-3.3-2b")
        self.assertIn("not installed", " ".join({x["id"]: " ".join(x["reasons"]) for x in r["rejected"]}["qwen3-4b-instruct-2507-q4km"].split()))

    def test_digest_mismatch_is_not_present(self):
        inv = {"ollama": {"models": [{"name": "bge-m3:latest", "digest": "0" * 64}]}}
        self.assertFalse(mr.probe(self.ms["bge-m3"], inv)["present"])
        self.assertIsNone(mr.probe(self.ms["bge-m3"], {})["present"])     # no inventory: unknown, not absent

    def test_unknown_capability_refused(self):
        with self.assertRaises(mr.RegistryError): mr.select(self.ms, "telepathy", "internal", BIG, CAT)


class Adapters(unittest.TestCase):
    def test_new_runtime_is_one_adapter(self):
        class Onnx(mr.Adapter):
            runtime = "onnx"
            def probe(self, m, inv): return {"present": m["runtime_ref"] in (inv or {}).get("onnx_files", []), "detail": "file list"}
        mr.register_adapter(Onnx)
        try:
            m = dict(copy.deepcopy(mr.load()["bge-m3"]), id="bge-onnx", runtime="onnx", runtime_ref="bge.onnx")
            self.assertTrue(mr.probe(mr.validate(m), {"onnx_files": ["bge.onnx"]})["present"])
        finally: mr.ADAPTERS.pop("onnx", None)

    def test_python_adapter(self):
        m = dict(copy.deepcopy(mr.load()["bge-m3"]), runtime="python", runtime_ref="docling==2.1.0")
        self.assertTrue(mr.probe(m, {"pythons": {"py": {"packages": {"docling": "2.1.0"}}}})["present"])
        self.assertFalse(mr.probe(m, {"pythons": {"py": {"packages": {"docling": "2.0.0"}}}})["present"])


class Activation(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.log = mr.ActivationLog(Path(self.d) / "act.jsonl"); self.ms = mr.load()

    def test_activate_deactivate_rollback_append_only(self):
        L = self.log
        L.append("activate", "granite-3.3-2b", "owner", "initial", alias="aurora-fast", models=self.ms)
        L.append("activate", "granite-3.3-8b", "owner", "try bigger", alias="aurora-fast", models=self.ms)
        self.assertEqual(L.current("aurora-fast"), "granite-3.3-8b")
        L.rollback("aurora-fast", "owner", "latency")
        self.assertEqual(L.current("aurora-fast"), "granite-3.3-2b")
        L.append("deactivate", "granite-3.3-2b", "owner", "maintenance", alias="aurora-fast")
        self.assertIsNone(L.current("aurora-fast"))
        self.assertEqual(len(L.events()), 4)                                    # nothing rewritten
        self.assertEqual([e["action"] for e in L.events()], ["activate", "activate", "activate", "deactivate"])

    def test_disable_blocks_activation_and_selection(self):
        L = self.log
        L.append("activate", "granite-3.3-2b", "owner", "initial", alias="aurora-fast")
        L.append("disable", "granite-3.3-2b", "owner", "licence issue")
        self.assertIsNone(L.current("aurora-fast"))
        with self.assertRaises(mr.RegistryError): L.append("activate", "granite-3.3-2b", "owner", "again", alias="aurora-fast")
        r = mr.select(self.ms, "chat", "internal", BIG, CAT, disabled=L.disabled())
        self.assertNotEqual(r["chosen"], "granite-3.3-2b")
        L.append("enable", "granite-3.3-2b", "owner", "cleared")
        self.assertEqual(L.current("aurora-fast"), "granite-3.3-2b")

    def test_changes_need_author_and_reason_and_known_model(self):
        with self.assertRaises(mr.RegistryError): self.log.append("activate", "bge-m3", "", "x", alias="a")
        with self.assertRaises(mr.RegistryError): self.log.append("activate", "bge-m3", "o", "", alias="a")
        with self.assertRaises(mr.RegistryError): self.log.append("activate", "nope", "o", "x", alias="a", models=self.ms)
        with self.assertRaises(mr.RegistryError): self.log.rollback("never", "o", "x")


class Capabilities(unittest.TestCase):
    def setUp(self): self.cs = cc.load()

    def test_shipped_contracts_load(self):
        self.assertIn("construction.tiling.area_estimate", self.cs)

    def test_tiling_is_experimental_never_commercial(self):
        c = self.cs["construction.tiling.area_estimate"]
        self.assertEqual(cc.maturity(c)["state"], "EXPERIMENTAL")
        led = {c["capability"]: {"real_engine": True, "contract_version": c["contract_version"]}}
        full = cc.maturity(c, ledger=led, approvals={c["capability"]: {"document": "DOC-X"}})
        self.assertEqual(full["state"], "EXPERIMENTAL")                         # capped by the contract
        self.assertIn("capped", full["reasons"][0])

    def test_commercial_cannot_be_declared(self):
        c = dict(self.cs["construction.tiling.area_estimate"]); c.pop("_file")
        with self.assertRaises(cc.ContractError): cc.validate(dict(c, status="COMMERCIAL"))

    def test_commercial_reachable_only_when_every_gate_passes(self):
        c = dict(self.cs["construction.tiling.area_estimate"], status="VALIDATED", engines=["bge-m3"], wired=True)
        led = {c["capability"]: {"real_engine": True, "contract_version": c["contract_version"]}}
        lic = {"bge-m3": ("COMMERCIAL_CONDITIONAL", "DOC-LIC-1")}
        appr = {c["capability"]: {"document": "DOC-OWNER-1"}}
        self.assertEqual(cc.maturity(c, led, lic, appr)["state"], "COMMERCIAL")          # all gates pass
        gaps = [(dict(c, wired=False), led, lic, appr, "not wired"),
                (c, led, {"bge-m3": ("COMMERCIAL_CONDITIONAL", None)}, appr, "without documentary approval"),
                (c, led, lic, {}, "owner approval"),
                (c, {}, lic, appr, "no real-engine validation"),
                (c, {c["capability"]: {"real_engine": False, "contract_version": c["contract_version"]}}, lic, appr, "no real-engine validation")]
        for cc_, led_, lic_, appr_, why in gaps:                                         # each single gap blocks it
            m = cc.maturity(cc_, led_, lic_, appr_); self.assertNotEqual(m["state"], "COMMERCIAL", why); self.assertIn(why, m["next"])
        self.assertEqual(cc.maturity(dict(c, status="EXPERIMENTAL"), led, lic, appr)["state"], "EXPERIMENTAL")   # a lower cap holds

    def test_ledger_for_other_contract_version_does_not_count(self):
        c = dict(self.cs["construction.tiling.area_estimate"], status="VALIDATED")
        led = {c["capability"]: {"real_engine": True, "contract_version": "0.9.0"}}
        self.assertEqual(cc.maturity(c, led)["state"], "EXPERIMENTAL")

    def test_bad_engine_licence_makes_unavailable(self):
        c = dict(self.cs["construction.tiling.area_estimate"], engines=["opencv"])
        for st in ("BLOCKED", "RESEARCH_ONLY", "LEGAL_REVIEW_REQUIRED"):
            self.assertEqual(cc.maturity(c, licences={"opencv": (st, None)})["state"], "UNAVAILABLE")
        self.assertEqual(cc.maturity(c, licences={})["state"], "UNAVAILABLE")    # unknown engine: fail closed

    def test_broken_implementation_is_planned(self):
        c = dict(self.cs["construction.tiling.area_estimate"], implementation="aurora_unified/tiling.py:does_not_exist")
        self.assertEqual(cc.maturity(c)["state"], "UNAVAILABLE"); self.assertIn("does not import", cc.maturity(c)["next"])

    def test_validation_errors(self):
        c = dict(self.cs["construction.tiling.area_estimate"]); c.pop("_file")
        for patch in ({"contract_version": "1.0"}, {"scopes": ["root"]}, {"scopes": []}, {"capability": "Tiling"},
                      {"implementation": "/etc/passwd:x"}, {"tests": []}, {"wired": "no"}, {"status": "PLANNED", "wired": True}):
            with self.assertRaises(cc.ContractError, msg=patch): cc.validate(dict(c, **patch))
        bad = dict(c); bad.pop("validator")
        with self.assertRaises(cc.ContractError): cc.validate(bad)

    def test_duplicate_capability_refused(self):
        d = tempfile.mkdtemp(); src = cc.CONTRACTS / "tiling_area_estimate.v1.json"
        for n in ("a.json", "b.json"): (Path(d) / n).write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
        with self.assertRaises(cc.ContractError): cc.load(d)

    def test_competence_report_lists_every_requested_competence(self):
        names = {r["competence"] for r in cc.report(licences={})}
        for n in ("volumes", "areas", "documents", "dimensions_cotas", "ifc", "dwg", "tiling", "knowledge_search", "budgets", "agents", "images", "content"):
            self.assertIn(n, names)
        for r in cc.report(licences={}):
            for row in r["capabilities"]: self.assertNotEqual(row["state"], "COMMERCIAL")


if __name__ == "__main__":
    unittest.main()
