"""S11 (Genesis phase II): images in /v1/chat/completions and /v1/messages are a native gateway feature (no install
patch), authorised like the extras photo step (scope vision, engine image, model aurora-vision) BEFORE anything runs, and
the vision model is reached only through the Core (and so its Guardian), never by a direct model-server call.
The Core is replaced by a recorder; no model runs.
Run: cd aurora_unified/tests && python -B -m unittest test_p2_s11_vision"""
import base64, io, json, pathlib, re, unittest
import p2_env  # noqa: F401
import keystore
from test_p2_f03_authz import Base

PNG = base64.b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 64).decode()
OPENAI = {"model": "aurora-fast", "messages": [{"role": "user", "content": [
    {"type": "text", "text": "o que se vê?"}, {"type": "image_url", "image_url": {"url": "data:image/png;base64," + PNG}}]}]}
ANTHROPIC = {"model": "aurora-fast", "max_tokens": 100, "messages": [{"role": "user", "content": [
    {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": PNG}}, {"type": "text", "text": "o que se vê?"}]}]}
UNIFIED = pathlib.Path(__file__).resolve().parents[1]


class VisionInChat(Base):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        for name, scopes, extra in [
            ("s11_vision", ["chat", "vision"], {}),
            ("s11_chat_only", ["chat"], {}),
            ("s11_no_vision_model", ["chat", "vision"], {"models": ["aurora-fast"]}),
            ("s11_engine_chat", ["chat", "vision"], {"engines": ["chat"]}),
            ("s11_docs", ["chat", "vision", "documents"], {}),
            ("s11_docs_no_readfile", ["chat", "vision", "documents"], {"engines": ["chat", "image"]}),
        ]:
            cls.keys[name], _ = keystore.create("p2-" + name, scopes=scopes, rate_chat=1000, max_conc=8, **extra)

    def setUp(self):
        super().setUp()
        import core_client
        self.sync_calls = []; self._sync = core_client.call_sync; rec = self.sync_calls
        def call_sync(method, path, payload=None, principal="gw", timeout=240):
            rec.append((path, payload, principal))
            return core_client.CoreResult(200, {"choices": [{"message": {"role": "assistant", "content": "uma casa"}}],
                                                "usage": {"prompt_tokens": 7, "completion_tokens": 3}}, {})
        core_client.call_sync = call_sync

    def tearDown(self):
        import core_client
        core_client.call_sync = self._sync; super().tearDown()

    def test_openai_image_goes_through_the_core_as_aurora_vision(self):
        st, j = self.post("s11_vision", "/v1/chat/completions", OPENAI)
        self.assertEqual(st, 200, j)
        self.assertEqual(j["model"], "aurora-vision"); self.assertEqual(j["choices"][0]["message"]["content"], "uma casa")
        self.assertEqual(len(self.sync_calls), 1)
        path, payload, principal = self.sync_calls[0]
        self.assertEqual((path, payload["model"]), ("/v1/chat/completions", "aurora-vision"))
        self.assertTrue(principal.startswith("gw:"), principal)
        parts = payload["messages"][-1]["content"]
        self.assertEqual([p["type"] for p in parts], ["text", "image_url"])
        self.assertTrue(parts[1]["image_url"]["url"].startswith("data:image/png;base64,"))

    def test_attached_file_needs_the_documents_scope_and_readfile_engine(self):
        """Revisão independente da fase II, D1: um ficheiro (não imagem) anexo no chat era lido e enviado ao modelo com
        uma chave só de chat+vision. Agora tem a mesma decisão que /v1/aurora/run: passo readfile + scope do tipo."""
        txt = base64.b64encode("Orçamento: 12 m2 de reboco".encode()).decode()
        body = {"model": "aurora-fast", "messages": [{"role": "user", "content": [
            {"type": "text", "text": "resume"}, {"type": "file", "file": {"filename": "nota.txt", "file_data": "data:text/plain;base64," + txt}}]}]}
        for key in ("s11_vision", "s11_docs_no_readfile"):
            st, j = self.post(key, "/v1/chat/completions", body)
            self.assertEqual(st, 403, (key, j)); self.assertEqual(self.sync_calls, [])
        anth = {"model": "aurora-fast", "max_tokens": 50, "messages": [{"role": "user", "content": [
            {"type": "document", "source": {"type": "base64", "media_type": "text/plain", "data": txt}}, {"type": "text", "text": "resume"}]}]}
        st, j = self.post("s11_vision", "/v1/messages", anth)
        self.assertEqual(st, 403, j); self.assertEqual(self.sync_calls, [])
        st, j = self.post("s11_docs", "/v1/chat/completions", body)
        self.assertEqual(st, 200, j); self.assertEqual(len(self.sync_calls), 1)

    def test_attached_pdf_needs_the_documents_scope(self):
        """Nova verificação do revisor: o caminho do PDF tinha a proteção mas nenhum teste."""
        pdf = base64.b64encode(b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF").decode()
        body = {"model": "aurora-fast", "messages": [{"role": "user", "content": [
            {"type": "text", "text": "resume"}, {"type": "file", "file": {"filename": "a.pdf", "file_data": "data:application/pdf;base64," + pdf}}]}]}
        st, j = self.post("s11_vision", "/v1/chat/completions", body)
        self.assertEqual(st, 403, j); self.assertEqual(self.sync_calls, [])

    def test_anthropic_image_goes_through_the_core(self):
        st, j = self.post("s11_vision", "/v1/messages", ANTHROPIC)
        self.assertEqual(st, 200, j); self.assertEqual(j["model"], "aurora-vision")
        self.assertEqual(self.sync_calls[0][1]["model"], "aurora-vision")

    def test_refusals_happen_before_any_model_call(self):
        for key, code in (("s11_chat_only", "permission_denied"), ("s11_no_vision_model", "model_not_allowed"), ("s11_engine_chat", "engine_not_allowed")):
            for path, body in (("/v1/chat/completions", OPENAI), ("/v1/messages", ANTHROPIC)):
                with self.subTest(key=key, path=path):
                    st, j = self.post(key, path, body)
                    self.assertEqual(st, 403, (key, path, j))
                    if path == "/v1/chat/completions": self.assertEqual(j["error"]["code"], code)   # /v1/messages answers in Anthropic error format
        self.assertEqual(self.sync_calls, []); self.assertEqual(self.core.calls, [])

    def test_text_chat_is_unchanged(self):
        st, j = self.post("s11_chat_only", "/v1/chat/completions", {"model": "aurora-fast", "messages": [{"role": "user", "content": "olá"}]})
        self.assertEqual(st, 200, j); self.assertEqual(self.sync_calls, []); self.assertEqual(self.models_upstream(), ["aurora-fast"])


class VisionBodyBudget(unittest.TestCase):
    def test_large_images_are_reduced_below_the_guardian_cap(self):
        from PIL import Image
        import random, extras, core_client
        rnd = random.Random(1); im = Image.new("RGB", (3000, 3000))
        im.putdata([(rnd.randrange(256), rnd.randrange(256), rnd.randrange(256)) for _ in range(3000 * 3000)])
        b = io.BytesIO(); im.save(b, "PNG"); raw = b.getvalue()
        sent = []; orig = core_client.call_sync
        core_client.call_sync = lambda m, p, payload=None, principal="gw", timeout=240: sent.append(payload) or core_client.CoreResult(
            200, {"choices": [{"message": {"content": "ok"}}], "usage": {}}, {})
        try:
            try: txt = extras.core_vision([{"role": "user", "content": "x", "images": [raw, raw]}])[0]
            except Exception as e: txt = e
        finally: core_client.call_sync = orig
        if sent:
            self.assertEqual(txt, "ok"); self.assertLessEqual(len(json.dumps(sent[0])), extras.VISION_BODY_MAX)
        else:   # random noise may not compress below the budget even at 640 px: then a clear 413, never an oversized body
            self.assertEqual(getattr(txt, "status", None), 413, txt)


class NoDirectModelServerCalls(unittest.TestCase):
    """Static guard (CEO phase II rule): no gateway module talks to the model server directly; only the Core does.
    control.py only checks which addresses listen on the model-server port (health), it sends nothing to it."""
    ALLOWED = {"control.py"}
    RX = re.compile(r"/api/(chat|generate|embed)\b|11434|OLLAMA_URL")

    def test_no_direct_ollama_in_gateway(self):
        bad = []
        for f in sorted(UNIFIED.glob("*.py")):
            if f.name in self.ALLOWED: continue
            for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
                if self.RX.search(line): bad.append("%s:%d" % (f.name, i))
        self.assertEqual(bad, [])
