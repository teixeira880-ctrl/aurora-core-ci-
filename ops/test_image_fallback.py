"""s_image: se o motor de visão falhar (ex.: modelo qwen3-vl não instalado → 404), usa o OCR em vez de devolver 502 (AC-FILE-01 F10)."""
import asyncio, os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "aurora_unified")]
import orchestrator as O
from errors import ApiError


class FakeRun:
    def __init__(self, ocr_text, vision_err=("engine_failure", "Engine failure: HTTPError: HTTP Error 404: Not Found")):
        self.limits, self.ocr_text, self.err, self.chat_sys, self.principal = [], ocr_text, vision_err, None, None
        self.policy = type("AllowAll", (), {"require_model": staticmethod(lambda m: m)})()   # integration with PR #1 (F03): s_image checks the model

    async def worker(self, name, op, **p):
        if op == "vision.observe": raise ApiError(502, self.err[0], self.err[1])
        if op == "ocr.read": return {"status": "observed" if self.ocr_text else "abstained", "text": self.ocr_text}
        raise AssertionError(op)


class T(unittest.TestCase):
    def setUp(self):
        self._lease, self._chat = O.core_client.Lease, O.s_chat
        class L:
            def __init__(self, *a): pass
            async def __aenter__(self): return self
            async def __aexit__(self, *a): return False
        O.core_client.Lease = L
        async def chat(run, text, out, sysx, mem, concise): run.chat_sys = sysx; out["answer"] = "ok"; out["status"] = "completed"
        O.s_chat = chat

    def tearDown(self):
        O.core_client.Lease, O.s_chat = self._lease, self._chat

    def test_ocr_fallback(self):
        r, out = FakeRun("Teste gratuito de 7 dias"), {}
        asyncio.run(O.s_image(r, b"x", "Quantos dias?", {}, out))
        self.assertEqual(out["status"], "completed"); self.assertIn("7 dias", r.chat_sys)
        self.assertTrue(any("visão indisponível" in l for l in r.limits))

    def test_no_text_abstains(self):
        r, out = FakeRun(""), {}
        asyncio.run(O.s_image(r, b"x", "?", {}, out))
        self.assertEqual(out["status"], "abstained")

    def test_timeout_still_raises(self):
        r = FakeRun("x", ("timeout", "Engine timeout"))
        with self.assertRaises(ApiError): asyncio.run(O.s_image(r, b"x", "?", {}, {}))


if __name__ == "__main__":
    unittest.main()
