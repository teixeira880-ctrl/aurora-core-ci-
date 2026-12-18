"""aps_md: Autodesk Model Derivative client for RVT/NWD/DGN, tested against a SIMULATED Autodesk (httpx.MockTransport).
No network, no credits. Checks: units, per-category sums, full path, cache, no second paid translation, secrets never leak."""
import asyncio, json, os, sys, tempfile, unittest
from pathlib import Path
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "aurora_unified")]
import httpx
import aps_md as A

SECRET = "s3cr3t-NAO-PODE-APARECER"
COLL = [
    {"objectid": 1, "name": "Basic Wall [101]", "properties": {"__category__": {"Category": "Revit Walls"},
        "Dimensions": {"Length": "5000.000 mm", "Area": "13.500 m^2", "Volume": "2.700 m^3"}, "Identity Data": {"Type Name": "Parede 20cm"}}},
    {"objectid": 2, "name": "Basic Wall [102]", "properties": {"__category__": {"Category": "Revit Walls"},
        "Dimensions": {"Length": "3.000 m", "Area": "8.100 m²", "Volume": "1.620 m³"}, "Identity Data": {"Type Name": "Parede 20cm"}}},
    {"objectid": 3, "name": "Floor [201]", "properties": {"__category__": {"Category": "Revit Floors"},
        "Dimensions": {"Area": "430.556 ft^2", "Volume": "1059.44 ft^3"}}},
    {"objectid": 4, "name": "Level 1", "properties": {"Identity Data": {"Name": "Level 1"}}},   # no Dimensions: not counted
]


TREE = [{"objectid": 1000, "name": "Model", "objects": [
    {"objectid": 1001, "name": "Walls", "objects": [{"objectid": 1002, "name": "Basic Wall", "objects": [
        {"objectid": 1003, "name": "Parede 20cm", "objects": [{"objectid": 1, "name": "Basic Wall [101]"}, {"objectid": 2, "name": "Basic Wall [102]"}]}]}]},
    {"objectid": 1010, "name": "Floors", "objects": [{"objectid": 1011, "name": "Floor", "objects": [{"objectid": 1012, "name": "Generic 150", "objects": [{"objectid": 3, "name": "Floor [201]"}]}]}]},
    {"objectid": 1020, "name": "Doors", "objects": [
        {"objectid": 1021, "name": "Single-Flush", "objects": [{"objectid": 1022, "name": "0915 x 2134", "objects": [{"objectid": 5, "name": "Single-Flush [301]"}]}]},
        {"objectid": 1023, "name": "Pocket_Slider", "objects": [{"objectid": 1024, "name": "PS", "objects": [{"objectid": 6, "name": "Pocket_Slider [302]"}]}]}]},
    {"objectid": 1030, "name": "Rooms", "objects": [{"objectid": 7, "name": "Sala 1 [401]"}]}]}]
COLL += [{"objectid": 5, "name": "Single-Flush [301]", "properties": {"Dimensions": {"Width": "915.000 mm"}}},
         {"objectid": 6, "name": "Pocket_Slider [302]", "properties": {"Identity Data": {"Mark": "P2"}}},
         {"objectid": 7, "name": "Sala 1 [401]", "properties": {"Dimensions": {"Area": "20.000 m^2"}}}]


class FakeAPS:
    def __init__(self, pending_polls=1):
        self.calls, self.jobs, self.polls, self.pending = [], 0, 0, pending_polls

    def __call__(self, req):
        u, m = str(req.url), req.method; self.calls.append((m, u))
        if u == A.TOKEN_URL: return httpx.Response(200, json={"access_token": "tok", "expires_in": 3599})
        if "/buckets/" in u and u.endswith("/details"): return httpx.Response(404, json={})
        if m == "POST" and u.endswith("/oss/v2/buckets"): return httpx.Response(200, json={"bucketKey": "x", "policyKey": "transient"})
        if "signeds3upload" in u and m == "GET": return httpx.Response(200, json={"urls": ["https://bucket.s3.amazonaws.com/up"], "uploadKey": "uk"})
        if u.startswith("https://bucket.s3.amazonaws.com"): return httpx.Response(200)
        if "signeds3upload" in u and m == "POST": return httpx.Response(200, json={"objectId": "urn:adsk.objects:os.object:b/o.rvt"})
        if u.endswith("/designdata/job"): self.jobs += 1; return httpx.Response(201, json={"result": "created"})
        if u.endswith("/manifest"):
            if not self.jobs: return httpx.Response(404, json={})
            self.polls += 1
            if self.polls <= self.pending: return httpx.Response(200, json={"status": "inprogress", "progress": "40% complete"})
            return httpx.Response(200, json={"status": "success"})
        if u.endswith("/metadata"): return httpx.Response(200, json={"data": {"metadata": [{"guid": "g3", "name": "{3D}", "role": "3d"}]}})
        if "/metadata/g3/properties" in u: return httpx.Response(200, json={"data": {"collection": COLL}})
        if u.split("?")[0].endswith("/metadata/g3"): return httpx.Response(200, json={"data": {"type": "objects", "objects": TREE}})
        return httpx.Response(500, json={"unexpected": u})


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); A.CACHE = Path(self.tmp.name)
        os.environ["APS_CLIENT_ID"], os.environ["APS_CLIENT_SECRET"] = "cid", SECRET
        A._token.clear(); A.POLL_SECONDS = 0
        self.fake = FakeAPS(); self._c = A._client
        A._client = lambda: httpx.AsyncClient(transport=httpx.MockTransport(self.fake))

    def tearDown(self):
        A._client = self._c; self.tmp.cleanup()
        for k in ("APS_CLIENT_ID", "APS_CLIENT_SECRET"): os.environ.pop(k, None)

    def test_units(self):
        self.assertAlmostEqual(A.to_si("5000.000 mm", 1), 5.0)
        self.assertAlmostEqual(A.to_si("13.5 m^2", 2), 13.5)
        self.assertAlmostEqual(A.to_si("430.556 ft^2", 2), 40.0, 2)
        self.assertAlmostEqual(A.to_si("1059.44 ft^3", 3), 30.0, 2)
        self.assertIsNone(A.to_si("12.0", 1)); self.assertIsNone(A.to_si(12.0, 1)); self.assertIsNone(A.to_si("3 m^2", 1))

    def test_full_path_sums_and_cache(self):
        r = asyncio.run(A.extract(b"RVT-bytes", "casa.rvt")); r = json.loads(json.dumps(r))
        cats = {c["categoria"]: c for c in r["vistas"][0]["categorias"]}
        w = cats["Walls"]
        self.assertEqual((w["elementos"], w["comprimento_m"], w["area_m2"], w["volume_m3"]), (2, 8.0, 21.6, 4.32))
        self.assertAlmostEqual(cats["Floors"]["area_m2"], 40.0, 2)
        self.assertEqual(cats["Doors"]["elementos"], 2)        # portas sem dimensões contam como instâncias
        self.assertEqual(cats["Rooms"]["area_m2"], 20.0); self.assertEqual(cats["Rooms"]["categoria_pt"], "Compartimentos")
        self.assertNotIn("Level 1", cats)
        self.assertIn(["Basic Wall / Parede 20cm", 2], w["tipos"])
        self.assertEqual(self.fake.jobs, 1); self.assertFalse(r["cache"])
        n = len(self.fake.calls)
        r2 = asyncio.run(A.extract(b"RVT-bytes", "casa.rvt"))
        self.assertTrue(r2["cache"]); self.assertEqual(len(self.fake.calls), n)   # second question: zero Autodesk calls
        r2 = json.loads(json.dumps(r2))
        txt = A.as_text(r); self.assertEqual(A.as_text(r2), txt)   # a partir da cache (listas JSON) também formata
        self.assertIn("Walls (Paredes): 2 elementos", txt); self.assertIn("8,00 m", txt)
        self.assertNotIn(SECRET, txt + json.dumps(r) + "".join(p.read_text() for p in A.CACHE.glob("*.json")))

    def test_pending_is_resumed_not_resubmitted(self):
        self.fake.pending = 10**6; A.POLL_BUDGET = 0
        with self.assertRaises(A.ApsError) as e: asyncio.run(A.extract(b"big", "m.nwd"))
        self.assertEqual(e.exception.code, "pending")
        self.fake.pending = 0; A.POLL_BUDGET = 150
        r = asyncio.run(A.extract(b"big", "m.nwd"))
        self.assertEqual(r["status"], "success"); self.assertEqual(self.fake.jobs, 1)

    def test_old_cache_is_recomputed_without_new_job(self):
        asyncio.run(A.extract(b"v1", "a.rvt")); p = next(A.CACHE.glob("*.json")); st = json.loads(p.read_text())
        st.pop("resumo_versao"); p.write_text(json.dumps(st))
        r = asyncio.run(A.extract(b"v1", "a.rvt"))
        self.assertEqual(self.fake.jobs, 1); self.assertEqual(r["resumo_versao"], A.RESUMO_VERSAO)

    def test_curtain_wall_panels_are_not_walls(self):
        tree = [{"objectid": 1, "name": "Model", "objects": [{"objectid": 2, "name": "Walls", "objects": [{"objectid": 3, "name": "Curtain Wall",
                 "objects": [{"objectid": 4, "name": "SH_Curtain", "objects": [{"objectid": 10, "name": "Curtain Wall [9]", "objects": [
                     {"objectid": 11, "name": "System Panel [91]"}, {"objectid": 12, "name": "Rectangular Mullion [92]"}]}]}]}]}]}]
        coll = [{"objectid": 10, "name": "Curtain Wall [9]", "properties": {"Dimensions": {"Area": "10.000 m^2"}}},
                {"objectid": 11, "name": "System Panel [91]", "properties": {"Dimensions": {"Area": "4.000 m^2"}}}]
        (c,) = A.summarize(coll, tree)
        self.assertEqual((c["categoria"], c["elementos"], c["area_m2"]), ("Walls", 1, 10.0))

    def test_not_configured(self):
        for k in ("APS_CLIENT_ID", "APS_CLIENT_SECRET"): os.environ.pop(k)
        A.CRED_FILE = Path(self.tmp.name) / "nao_existe.env"
        self.assertFalse(A.configured())

    def test_cred_file(self):
        for k in ("APS_CLIENT_ID", "APS_CLIENT_SECRET"): os.environ.pop(k)
        f = Path(self.tmp.name) / "aps.env"; f.write_text("APS_CLIENT_ID=abc\nAPS_CLIENT_SECRET=\"xyz\"\n", encoding="utf-8")
        A.CRED_FILE = f
        self.assertEqual(A.credentials(), {"APS_CLIENT_ID": "abc", "APS_CLIENT_SECRET": "xyz"})

    def test_unsafe_upload_url_refused(self):
        with self.assertRaises(A.ApsError): A._safe_s3("https://evil.example.com/x")


if __name__ == "__main__":
    unittest.main()


class Orchestrator(unittest.TestCase):
    """s_readfile + s_aps: when the question needs elements, the APS result enters the model context and replaces the 'export to IFC' limit."""
    def run_read(self, question, raw=b"x", fail=None):
        import orchestrator as O
        class Run:
            limits, steps, engines = [], [], []
            policy = type("AllowAll", (), {"require_scope": staticmethod(lambda s: s), "require_model": staticmethod(lambda m: m)})()   # integration with PR #1 (F03): s_readfile checks the scope
            async def worker(self, name, op, **p):
                return {"kind": "rvt", "summary": {"versao_revit": "2024"}, "text": "Revit 2024", "limits": ["exporte o modelo para IFC"]}
        calls = []
        async def fake_extract(raw, name):
            calls.append(name)
            if fail: raise A.ApsError("translation_failed", fail)
            return {"vistas": [{"nome": "{3D}", "papel": "3d", "objetos": 4, "categorias": A.summarize(COLL, TREE)}], "cache": False}
        old = (A.extract, A.configured); A.extract, A.configured = fake_extract, (lambda: True)
        try:
            run, out = Run(), {}
            run.limits, run.steps, run.engines = [], [], []
            asyncio.run(O.s_readfile(run, "casa.rvt", raw, question, out, {}))
        finally:
            A.extract, A.configured = old
        return run, out, calls

    def test_measure_question_uses_aps(self):
        run, out, calls = self.run_read("Quantos metros quadrados de paredes tem o modelo?")
        self.assertEqual(calls, ["casa.rvt"]); self.assertIn("Walls (Paredes): 2 elementos", out["_filectx"])
        self.assertNotIn("exporte o modelo para IFC", run.limits)

    def test_version_question_does_not_spend_credits(self):
        run, out, calls = self.run_read("Em que versão foi gravado?")
        self.assertEqual(calls, []); self.assertIn("exporte o modelo para IFC", out["_filectx"])


def utf16(t): return t.encode("utf-16-le")


class OldAndFailed(Orchestrator):
    """Sem medições da Autodesk, a Aurora abstém-se: nunca entrega contagens ou áreas 'típicas' (casa_tnta.rvt, 06/12/2026)."""
    def test_revit_2009_is_not_sent_and_abstains(self):
        raw = b"\0" * 64 + utf16("Revit Build: 20080321_1900\r\n") + b"\0" * 64
        run, out, calls = self.run_read("Quantas paredes e qual a área?", raw)
        self.assertEqual(calls, []); self.assertEqual(out["status"], "abstained")
        self.assertIn("Revit 2009", out["answer"]); self.assertIn("IFC", out["answer"]); self.assertIn("Não apresento valores estimados", out["answer"])

    def test_translation_failure_abstains_with_version(self):
        raw = utf16("Format: 2024\r\n")
        run, out, calls = self.run_read("Consegues medir as paredes?", raw, fail="A Autodesk não conseguiu traduzir")
        self.assertEqual(calls, ["casa.rvt"]); self.assertEqual(out["status"], "abstained"); self.assertIn("Revit 2024", out["answer"])

    def test_bim_version(self):
        import orchestrator as O
        self.assertEqual(O.bim_version(utf16("Format: 2021")), (2021, "indicada no ficheiro"))
        self.assertEqual(O.bim_version(utf16("Build: 20230315_1500"))[0], 2024)
        self.assertEqual(O.bim_version(b"nada"), (None, None))
