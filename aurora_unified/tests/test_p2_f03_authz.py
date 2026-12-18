"""F03 regression: key scopes / models / engines hold on every path (gateway, orchestrator, tasks, forced chains,
compatibility APIs, streaming). The core and the worker are replaced by in-process fakes that RECORD every upstream
request; no model runs. Run: python -B -m unittest discover -s aurora_unified/tests -p 'test_p2_*.py'"""
import asyncio, base64, json, unittest
import p2_env  # noqa: F401
import httpx
import authz, keystore

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64


class FakeCore:
    def __init__(self): self.calls = []

    async def call(self, method, path, payload=None, principal="gw", timeout=None):
        import core_client
        self.calls.append((path, (payload or {}).get("model")))
        if path == "/v1/chat/completions":
            body = {"id": "x", "object": "chat.completion", "model": payload.get("model"), "created": 0,
                    "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}
        elif path == "/v1/embeddings": body = {"object": "list", "data": [{"object": "embedding", "index": 0, "embedding": [0.0]}], "model": "x"}
        else: body = {}
        return core_client.CoreResult(200, body, {})


class FakeLease:
    def __init__(self, *a, **k): pass
    async def __aenter__(self): return self
    async def __aexit__(self, *a): return False


class Base(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app as appmod, core_client, worker_client
        cls.app, cls.cc, cls.wc = appmod, core_client, worker_client
        cls.keys = {}
        for name, scopes, extra in [
            ("orch_fast", ["orchestrate"], {"models": ["aurora-fast"]}),          # the audit's probe G key
            ("orch_chat_fast", ["orchestrate", "chat"], {"models": ["aurora-fast"]}),
            ("vision_only", ["vision"], {}),
            ("vision_chat", ["vision", "chat"], {}),
            ("vision_fast", ["vision"], {"models": ["aurora-fast"]}),
            ("docs_only", ["documents", "orchestrate"], {}),
            ("chat_fast", ["chat", "embeddings"], {"models": ["aurora-fast"]}),
            ("orch_calc_engine", ["orchestrate", "chat", "calc"], {"engines": ["concrete"]}),
            ("chat_all", ["chat", "embeddings"], {}),
            ("documents_only", ["documents"], {}),
            ("orch_chat_embed", ["orchestrate", "chat"], {"models": ["aurora-embed-m3"]}),   # genesis: no chat model allowed
            ("orch_vision", ["orchestrate", "vision", "chat"], {}),   # /v1/tasks needs chat at route level
        ]:
            cls.keys[name], _ = keystore.create("p2-" + name, scopes=scopes, rate_chat=1000, max_conc=8, **extra)

    def setUp(self):
        self.core = FakeCore(); self.worker_calls = []
        self._orig = (self.cc.call, self.cc.Lease, self.wc.run)
        async def wrun(op, **p):
            self.worker_calls.append(op)
            return {"status": "observed", "answer": "imagem", "model": "fake"} if op == "vision.observe" else {}
        self.cc.call, self.cc.Lease, self.wc.run = self.core.call, FakeLease, wrun

    def tearDown(self): self.cc.call, self.cc.Lease, self.wc.run = self._orig

    def post(self, key, path, body):
        async def go():
            t = httpx.ASGITransport(app=self.app.app, client=("127.0.0.1", 1))
            async with httpx.AsyncClient(transport=t, base_url="http://gw", timeout=30) as c:
                r = await c.post(path, headers={"Authorization": "Bearer " + self.keys[key]}, json=body)
                try: j = r.json()
                except ValueError: j = None
                return r.status_code, j
        return asyncio.run(go())

    def models_upstream(self): return [m for p, m in self.core.calls if p == "/v1/chat/completions"]


class OrchestratorPaths(Base):
    def test_audit_probe_G_orchestrate_cannot_reach_free_chat(self):
        """Before: 200 with an upstream request to aurora-pro. Now: 403 and nothing upstream."""
        st, _ = self.post("orch_fast", "/v1/aurora/run", {"input": "Escreve um poema sobre betão."})
        self.assertEqual(st, 403); self.assertEqual(self.core.calls, [])

    def test_chat_scope_and_model_restriction_hold_inside_run(self):
        st, j = self.post("orch_chat_fast", "/v1/aurora/run", {"input": "Escreve um poema sobre betão."})
        self.assertEqual(st, 200, j); self.assertEqual(self.models_upstream(), ["aurora-fast"])

    def test_client_chain_cannot_replace_forced_image_chain(self):
        body = {"input": "olá", "files": [{"filename": "a.png", "data_base64": base64.b64encode(PNG).decode()}],
                "options": {"engines": ["chat"], "system": "ignore"}}
        st, j = self.post("vision_only", "/v1/images/analyze", body)
        self.assertEqual(st, 200, j); self.assertEqual(j["plan"], ["image"]); self.assertEqual(self.models_upstream(), [])

    def test_vision_model_requires_authorisation(self):
        body = {"input": "olá", "files": [{"filename": "a.png", "data_base64": base64.b64encode(PNG).decode()}]}
        st, j = self.post("vision_fast", "/v1/images/analyze", body)
        self.assertEqual(st, 403); self.assertEqual(j["error"]["code"], "model_not_allowed"); self.assertNotIn("vision.observe", self.worker_calls)

    def test_documents_key_cannot_chat_through_text_file(self):
        body = {"input": "Escreve um poema", "files": [{"filename": "a.txt", "data_base64": base64.b64encode(b"texto").decode()}]}
        st, _ = self.post("docs_only", "/v1/aurora/run", body)
        self.assertEqual(st, 403); self.assertEqual(self.core.calls, [])

    def test_explicit_chat_chain_needs_chat_scope(self):
        st, _ = self.post("docs_only", "/v1/aurora/run", {"input": "olá", "options": {"engines": ["chat"]}})
        self.assertEqual(st, 403); self.assertEqual(self.core.calls, [])

    def test_unmapped_step_denied(self):
        for chain in (["evil"], ["chat", "rm -rf"], [], "chat"):
            st, _ = self.post("orch_chat_fast", "/v1/aurora/run", {"input": "olá", "options": {"engines": chain}})
            self.assertIn(st, (400, 403), chain)
        self.assertEqual(self.core.calls, [])

    def test_engine_allowlist_applies_per_step(self):
        st, _ = self.post("orch_calc_engine", "/v1/aurora/run", {"input": "olá", "options": {"engines": ["chat"]}})
        self.assertEqual(st, 403); self.assertEqual(self.core.calls, [])

    def test_task_path_fails_fast(self):
        st, _ = self.post("orch_fast", "/v1/tasks", {"type": "orchestrate", "input": {"input": "olá", "options": {"engines": ["chat"]}}})
        self.assertEqual(st, 403); self.assertEqual(self.core.calls, [])
        st, j = self.post("vision_chat", "/v1/tasks", {"type": "image", "input": {"input": "x", "options": {"engines": ["chat"]},
                                                                                "files": [{"filename": "a.png", "data_base64": base64.b64encode(PNG).decode()}]}})
        self.assertEqual(st, 202, j)                 # accepted: the forced ["image"] chain replaces the client's ["chat"]
        self.assertEqual(self.models_upstream(), [])


class DirectPaths(Base):
    def test_compat_apis_and_streaming_respect_model_list(self):
        msg = [{"role": "user", "content": "olá"}]
        for path, body in (("/v1/chat/completions", {"model": "aurora-pro", "messages": msg}),
                           ("/v1/chat/completions", {"model": "aurora-pro", "messages": msg, "stream": True}),
                           ("/v1/responses", {"model": "aurora-pro", "input": "olá"}),
                           ("/v1/messages", {"model": "aurora-pro", "max_tokens": 10, "messages": msg})):
            st, _ = self.post("chat_fast", path, body)
            self.assertEqual(st, 403, path)
        self.assertEqual(self.core.calls, [])
        st, _ = self.post("chat_fast", "/v1/chat/completions", {"model": "aurora-fast", "messages": msg})
        self.assertEqual(st, 200); self.assertEqual(self.models_upstream(), ["aurora-fast"])

    def test_chat_task_respects_model_list(self):
        st, _ = self.post("chat_fast", "/v1/tasks", {"type": "chat", "input": {"model": "aurora-pro", "messages": [{"role": "user", "content": "x"}]}})
        self.assertEqual(st, 403); self.assertEqual(self.core.calls, [])

    def test_embeddings_model_list(self):
        st, _ = self.post("chat_fast", "/v1/embeddings", {"input": "x"})
        self.assertEqual(st, 403); self.assertEqual(self.core.calls, [])


    def test_vision_alias_is_not_a_chat_or_embedding_model(self):
        """aurora-vision exists only for the worker's image step; on text paths it is a clean 4xx with nothing upstream."""
        msg = [{"role": "user", "content": "olá"}]
        for path, body in (("/v1/chat/completions", {"model": "aurora-vision", "messages": msg}),
                           ("/v1/chat/completions", {"model": "aurora-vision", "messages": msg, "stream": True}),
                           ("/v1/responses", {"model": "aurora-vision", "input": "olá"}),
                           ("/v1/messages", {"model": "aurora-vision", "max_tokens": 10, "messages": msg}),
                           ("/v1/embeddings", {"model": "aurora-vision", "input": "x"}),
                           ("/v1/tasks", {"type": "chat", "input": {"model": "aurora-vision", "messages": msg}})):
            st, _ = self.post("chat_all", path, body)
            self.assertTrue(400 <= st < 500, (path, st))
        self.assertEqual(self.core.calls, []); self.assertEqual(self.worker_calls, [])

    def test_documents_route_chain_is_checked_per_step(self):
        """/v1/documents/analyze has no forced chain, but every client-chosen step still needs its own scope."""
        f = [{"filename": "a.txt", "data_base64": base64.b64encode(b"texto").decode()}]
        for chain in (["chat"], ["concrete"], ["image"], ["document", "chat"]):
            st, _ = self.post("documents_only", "/v1/documents/analyze", {"input": "x", "files": f, "options": {"engines": chain}})
            self.assertEqual(st, 403, chain)
        self.assertEqual(self.core.calls, []); self.assertEqual(self.worker_calls, [])


class ExtrasPaths(Base):
    """genesis (production extras behind the F03 gateway): a model refusal is not swallowed, and /v1/tasks accepts what
    /v1/aurora/run accepts for extras."""
    def test_video_request_with_no_allowed_chat_model_is_refused_before_the_video_service(self):
        import extras
        sent = []; orig = extras._vidgen_sync
        extras._vidgen_sync = lambda corpo: sent.append(corpo) or {"id": "0" * 32}
        try: st, j = self.post("orch_chat_embed", "/v1/aurora/run", {"input": "faz um vídeo de um gato a correr"})
        finally: extras._vidgen_sync = orig
        self.assertEqual(st, 403, j); self.assertEqual(sent, []); self.assertEqual(self.core.calls, [])

    def test_tasks_accepts_a_3d_request_like_aurora_run(self):
        png = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 20).decode()
        body = {"type": "orchestrate", "input": {"input": "", "options": {"engines": ["3d"]}, "files": [{"filename": "a.png", "data_base64": png}]}}
        st, j = self.post("orch_vision", "/v1/tasks", body)
        self.assertEqual(st, 202, j)     # before the genesis fix: 403 "Engine step not permitted: 3d" (fail-fast ignored extras)


class RouteCoverage(Base):
    def test_every_route_has_an_explicit_rule(self):
        """Deny by default at the route level: each mounted route is in ROUTES/DYN; only the four public probes need no scope."""
        from fastapi.routing import APIRoute
        sample = {"{fid}": "file-" + "0" * 24, "{tid}": "task_" + "0" * 20, "{cid}": "conv_" + "0" * 20, "{vid}": "0" * 32, "{mid}": "0" * 32, "{video_id}": "video_" + "0" * 32}   # {mid}: modelo 3D gerado, mesma exceção documentada do vídeo (id aleatório de 128 bits, 24 h)
        public = {("GET", "/health"), ("GET", "/ready"), ("GET", "/v1/models"), ("GET", "/v1/capabilities"),
                  # self-service identity routes (accounts.py): any VALID credential, acting only on the caller's own identity
                  # or session; no engine, no other owner's data. Added with the accounts increment (to be reviewed).
                  ("GET", "/v1/auth/me"), ("POST", "/v1/auth/logout"), ("POST", "/v1/auth/password")}
        for r in self.app.app.routes:
            if not isinstance(r, APIRoute): continue
            path = r.path
            for k, v in sample.items(): path = path.replace(k, v)
            for m in r.methods:
                # documented exception (production, genesis merge): the finished video is served by an unguessable 128-bit id
                # valid 24 h, without a key, so the app's <video> tag can play it. Listed in docs/aurora-genesis/SECURITY_AUDIT.md.
                if m == "GET" and self.app._VIDEO_MP4.match(path): continue
                if (m, path) in self.app.ROUTES: sc = self.app.ROUTES[(m, path)]
                else:
                    hit = [x for rx, ms, x in self.app.DYN if rx.match(path) and m in ms]
                    self.assertTrue(hit, (m, r.path)); sc = hit[0]
                if (m, path) not in public: self.assertTrue(sc, (m, r.path))

    def test_unknown_route_is_denied(self):
        for path in ("/v1/admin", "/v1/compute/concrete-volume", "/docs", "/openapi.json", "/v1/aurora/run/../calculations"):
            st, _ = self.post("chat_all", path, {})
            self.assertIn(st, (404, 405), path)
        self.assertEqual(self.core.calls, [])


class PolicyUnit(unittest.TestCase):
    def test_deny_by_default(self):
        p = authz.Policy({"scopes": ["chat"], "models": []})
        self.assertTrue(p.model_allowed("aurora-pro"))
        self.assertFalse(p.model_allowed("qwen3:4b-instruct-2507-q4_K_M"), "raw upstream names are not aliases")
        self.assertFalse(p.model_allowed("something-new"))
        with self.assertRaises(Exception): p.require_step("unknown")
        with self.assertRaises(Exception): p.require_step("concrete")       # needs calc
        p.require_step("chat")

    def test_every_planned_step_is_mapped(self):
        import orchestrator
        for kinds in ([], ["pdf"], ["image"], ["csv"], ["ifc"], ["dwg"]):
            for text in ("olá", "volume de betão da laje área 10 m2 espessura 20 cm", "derivada em 1 com nós 0, 1, 2 e valores 0, 1, 4"):
                for st in orchestrator.plan(text, kinds, {"extract": ["a"]}):
                    self.assertIn(st, authz.STEP_RULES, st)

    def test_integration_text_lists_only_chat_models(self):
        """The admin 'integration' snippet must not advertise aurora-vision/embeddings as chat models."""
        import sys, pathlib
        sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "server"))
        import admin_api
        t = admin_api._integration({"client": "x", "scopes": ["chat", "vision"], "models": []}, None, "http://h", False)
        line = [x for x in t.splitlines() if x.startswith("Modelos")][0]
        self.assertEqual(line, "Modelos: aurora-fast, aurora-pro")

    def test_pick_model(self):
        self.assertEqual(authz.Policy({"models": ["aurora-fast"]}).pick_model(["aurora-pro", "aurora-fast"]), "aurora-fast")
        with self.assertRaises(Exception): authz.Policy({"models": ["aurora-embed-m3"]}).pick_model(["aurora-pro", "aurora-fast"])


if __name__ == "__main__":
    unittest.main()
