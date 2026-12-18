"""Genesis fase III: os achados pendentes das auditorias anteriores (F1-D2, F1-V1, F1-P1, F2-D5, F2-D7, F2-D11).
Nenhum modelo corre. Run: cd aurora_unified/tests && python -B -m unittest test_p3_pending_findings"""
import asyncio, unittest
import httpx
import p2_env  # noqa: F401
import keystore, websearch
from test_p2_f03_authz import Base


class Pii(unittest.TestCase):   # F2-D5
    def test_more_personal_data_is_removed_and_normal_queries_are_untouched(self):
        for t, gone in [("ligar 21 345 67 89", "21 345"), ("tel 06 12 34 56 78", "06 12"), ("nasci a 03/04/1980", "1980"),
                        ("código 4000-123", "4000"), ("moro na Rua das Flores 12, Porto", "Flores"), ("chamo-me João Silva", "João")]:
            self.assertNotIn(gone, websearch.redact(t), t)
        for t in ("preço do cimento hoje", "betão 25/30 a 120.50 euros", "norma EN 1992-1-1"):
            self.assertEqual(websearch.redact(t), t)


class Limits(unittest.TestCase):   # F1-V1 (same limiter class as the web search)
    def test_limit_and_memory_bound(self):
        t = [0.0]; lim = websearch.Limits(per_client=3, global_min=10 ** 6, global_day=10 ** 7, clock=lambda: t[0])
        for _ in range(3): lim.take("a")
        with self.assertRaises(websearch.Limited): lim.take("a")
        lim.take("b")
        for i in range(10_005): lim.take("c%d" % i)
        t[0] += 120; lim.take("z"); self.assertLess(len(lim.hits), 100)


class VideoRoute(Base):
    def test_keyless_video_content_is_rate_limited(self):
        import app
        old = app.video_limits; app.video_limits = websearch.Limits(per_client=2, global_min=100, global_day=10 ** 6)
        try:
            async def go():
                t = httpx.ASGITransport(app=self.app.app, client=("127.0.0.1", 1))
                async with httpx.AsyncClient(transport=t, base_url="http://gw", timeout=30) as c:
                    return [(await c.get("/v1/aurora/videos/%s/content" % ("0" * 32))).status_code for _ in range(4)]
            codes = asyncio.run(go())
        finally: app.video_limits = old
        self.assertEqual(codes[:2], [404, 404]); self.assertEqual(codes[2:], [429, 429])


class ProcessGuard(unittest.TestCase):   # F1-P1
    def test_more_than_one_process_is_refused(self):
        import process_guard
        process_guard.check({}); process_guard.check({"WEB_CONCURRENCY": "1"})
        for k in ("WEB_CONCURRENCY", "UVICORN_WORKERS", "AUA_WORKERS"):
            with self.assertRaises(SystemExit): process_guard.check({k: "2"})


class PlanSeesWhatExecutionSees(unittest.TestCase):   # F1-D2
    def test_plan_uses_the_same_input_limit_as_execution(self):
        import pathlib
        s = (pathlib.Path(__file__).resolve().parents[1] / "app.py").read_text(encoding="utf-8")
        self.assertIn('orchestrator.plan(req["input"][:config.entrada_max()]', s)
        self.assertNotIn('orchestrator.plan(req["input"][:config.MAX_CONTEXT_CHARS]', s)


class ChatModelAndWebNotice(Base):   # F2-D11, F2-D7
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.keys["p3_chat"], _ = keystore.create("p3-chat", scopes=["orchestrate", "chat", "calc"], rate_chat=1000, max_conc=8)

    def test_image_step_needs_a_chat_model_up_front(self):
        import authz
        self.assertIn("image", authz.CHAT_STEPS)

    def test_web_asked_but_off_is_stated(self):
        import extras
        old = extras.WEB_ON; extras.WEB_ON = False
        try:
            st, j = self.post("p3_chat", "/v1/aurora/run", {"input": "qual é a notícia de hoje?", "options": {"web": True}})
        finally: extras.WEB_ON = old
        self.assertEqual(st, 200, j)
        self.assertTrue(any("desativada" in x for x in j.get("limitations", [])), j)


if __name__ == "__main__": unittest.main()
