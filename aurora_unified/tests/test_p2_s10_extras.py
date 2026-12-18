"""S10 (Genesis phase II): every extras step (video analysis, 3D, video and image generation, web, phone agent, voice,
direct photo vision) is authorised up front by ONE decision (extras.authorize -> authz.Policy.require_extra): scope,
engine allowlist and the models the step will use. Nothing reaches an engine after a refusal, on /v1/aurora/run and at
/v1/tasks submission. Engines are replaced by recorders; no model or service runs.
Run: cd aurora_unified/tests && python -B -m unittest test_p2_s10_extras"""
import base64, unittest
import p2_env  # noqa: F401
import keystore
from test_p2_f03_authz import Base

PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 64).decode()
MP4 = base64.b64encode(b"\x00\x00\x00\x18ftypmp42" + b"0" * 64).decode()
FOTO = [{"filename": "a.png", "data_base64": PNG}]
VIDEO = [{"filename": "a.mp4", "data_base64": MP4}]
ALL = ["orchestrate", "chat", "vision", "calc"]

# (name, body) of one request per extras step
REQUESTS = {
    "videogen": {"input": "faz um vídeo de um gato a correr"},
    "imagegen": {"input": "gera uma imagem de uma casa de pedra"},
    "web": {"input": "qual é a notícia de hoje?", "options": {"web": True}},
    "agent": {"input": "abre a calculadora", "options": {"agente": {"ecra": []}}},
    "3d": {"input": "", "files": FOTO, "options": {"engines": ["3d"]}},
    "video": {"input": "o que se vê?", "files": VIDEO},
    "image": {"input": "o que se vê nesta foto?", "files": FOTO},
}


class S10(Base):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for name, scopes, extra in [
            ("s10_engine_concrete", ALL, {"engines": ["concrete"]}),           # all scopes, but limited to one engine
            ("s10_no_vision_model", ALL, {"models": ["aurora-fast"]}),         # no vision model
            ("s10_vision_model", ALL, {"models": ["aurora-fast", "aurora-vision"], "engines": ["image", "chat"]}),
            ("s10_unrestricted", ALL, {}),
            ("s10_voice_off", ALL, {"engines": ["chat", "image"]}),
            ("s10_vision_model_only", ALL, {"models": ["aurora-vision"]}),     # no chat model at all
        ]:
            cls.keys[name], _ = keystore.create("p2-" + name, scopes=scopes, rate_chat=1000, max_conc=8, **extra)

    def setUp(self):
        super().setUp()
        import extras
        self.x = extras; self.hits = []; rec = self.hits
        self._saved = {n: getattr(extras, n) for n in ("_vidgen_sync", "_imggen_sync", "_vision", "_3d_sync", "_transcribe_sync",
                                                       "_search", "_search_ddg", "_video_sync", "_ocr_sync", "WEB_ON", "CMD_3D")}
        extras._vidgen_sync = lambda corpo: rec.append("videogen") or {"id": "0" * 32}
        extras._imggen_sync = lambda p, w, h: rec.append("imagegen") or {"png_base64": PNG}
        extras._vision = lambda img, q: rec.append("vision") or "uma casa"
        extras._3d_sync = lambda raw, cmd=None: rec.append("3d") or (b"glb", "")
        extras._transcribe_sync = lambda raw: rec.append("stt") or ("olá", "pt")
        extras._search = lambda q, lang: rec.append("web") or []
        extras._search_ddg = lambda q, lang: rec.append("web") or []
        extras._video_sync = lambda raw, q, n: rec.append("video") or (1.0, [{"segundo": 0, "descricao": "x"}], None)
        extras._ocr_sync = lambda raw: rec.append("ocr") or ""
        extras.WEB_ON = True

    def tearDown(self):
        for n, v in self._saved.items(): setattr(self.x, n, v)
        super().tearDown()

    def nothing_ran(self, what):
        self.assertEqual(self.hits, [], what); self.assertEqual(self.core.calls, [], what); self.assertEqual(self.worker_calls, [], what)

    # ---- negative: refused before any engine, on the run route and at task submission
    def test_engine_allowlist_holds_for_every_extras_step(self):
        for step, body in REQUESTS.items():
            with self.subTest(step=step):
                st, j = self.post("s10_engine_concrete", "/v1/aurora/run", body)
                self.assertEqual(st, 403, (step, j)); self.assertEqual(j["error"]["code"], "engine_not_allowed", step)
                self.nothing_ran(step)

    def test_engine_allowlist_holds_at_task_submission(self):
        for step, body in REQUESTS.items():
            with self.subTest(step=step):
                st, j = self.post("s10_engine_concrete", "/v1/tasks", {"type": "orchestrate", "input": body})
                self.assertEqual(st, 403, (step, j)); self.nothing_ran(step)

    def test_vision_steps_need_a_vision_model(self):
        for step in ("image", "3d", "video"):
            with self.subTest(step=step):
                st, j = self.post("s10_no_vision_model", "/v1/aurora/run", REQUESTS[step])
                self.assertEqual(st, 403, (step, j)); self.assertEqual(j["error"]["code"], "model_not_allowed", step)
                self.nothing_ran(step)

    def test_chat_steps_need_a_chat_model(self):
        """Revisão independente da fase II, T1: os passos que terminam no modelo de conversa exigem aurora-fast ou aurora-pro."""
        for step in ("videogen", "imagegen", "web", "agent", "video"):
            with self.subTest(step=step):
                st, j = self.post("s10_vision_model_only", "/v1/aurora/run", REQUESTS[step])
                self.assertEqual(st, 403, (step, j)); self.assertEqual(self.hits, [])

    def test_voice_is_a_step_of_its_own(self):
        body = {"input": "", "files": [{"filename": "a.ogg", "data_base64": base64.b64encode(b"OggS" + b"0" * 64).decode()}],
                "options": {"voz": True}}
        st, j = self.post("s10_voice_off", "/v1/aurora/run", body)
        self.assertEqual(st, 403, j); self.nothing_ran("voice")
        st, j = self.post("s10_voice_off", "/v1/tasks", {"type": "orchestrate", "input": body})
        self.assertEqual(st, 403, j); self.nothing_ran("voice task")

    # ---- positive: the same requests still run for keys allowed to run them (compatibility)
    def test_photo_vision_runs_for_a_key_allowed_the_engine_and_model(self):
        st, j = self.post("s10_vision_model", "/v1/aurora/run", REQUESTS["image"])
        self.assertEqual(st, 200, j); self.assertEqual(self.hits, ["vision"])

    def test_unrestricted_key_keeps_every_extras_step(self):
        for step in ("imagegen", "web", "image", "video"):
            with self.subTest(step=step):
                self.hits.clear()
                st, j = self.post("s10_unrestricted", "/v1/aurora/run", REQUESTS[step])
                self.assertEqual(st, 200, (step, j)); self.assertTrue(self.hits, step)


class RouteIsTheOnlyDispatch(unittest.TestCase):
    """claims() and maybe() both come from route(): the same request cannot be an extras request for one and not the other."""
    def test_claims_is_route(self):
        import extras
        c = {"owner": "o", "key": {"scopes": ALL}}
        old = extras.WEB_ON; extras.WEB_ON = True
        try:
            for step in ("videogen", "imagegen", "web", "agent"):   # requests without files: no file store needed
                self.assertEqual(extras.route(c, REQUESTS[step], None)[0], step)
                self.assertTrue(extras.claims(c, REQUESTS[step], None))
            extras.WEB_ON = False   # web off: the normal path answers (review D3), so it is not an extras request
            self.assertIsNone(extras.route(c, REQUESTS["web"], None))
        finally: extras.WEB_ON = old
        q = {"input": "quanto betão para uma laje de 5x4x0.2?"}
        self.assertIsNone(extras.route(c, q, None)); self.assertFalse(extras.claims(c, q, None))
