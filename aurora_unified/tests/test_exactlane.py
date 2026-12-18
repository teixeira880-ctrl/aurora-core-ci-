"""Exact lane of the Model Router (exactlane.py + router + conversations). SIMULATED core (fixed replies); exactmath is real.
The route table is patched: whether the exact lane is used in production depends on the MEASURED table only."""
import json, os, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

_tmp = tempfile.TemporaryDirectory()
os.environ["AUA_DATA"] = str(Path(_tmp.name) / "data"); os.environ["AUA_LOGS"] = str(Path(_tmp.name) / "logs")
AU = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AU))
import httpx, app, conversations as cv, core_client, exactlane, keystore, router  # noqa: E402

TABLE = {"version": "test", "default": ["aurora-pro", "aurora-fast"], "evidence": None,
         "routes": {"math": {"models": ["exact:aurora-pro", "aurora-pro"], "basis": "test"}}}
Q = "A Ana tem 16 ovos, come 3 e usa 4. Vende o resto a 2 euros cada. Quanto ganha por dia?"
PROGRAM = "```python\neggs_left = 16 - 3 - 4\nanswer = eggs_left * 2\n```"


def tearDownModule():
    app.log.removeHandler(app._h); app._h.close(); cv.reset_for_tests(); _tmp.cleanup()


class Unit(unittest.TestCase):
    def test_template_is_the_measured_one(self):
        sys.path.insert(0, str(AU.parent / "ops" / "bench" / "general"))
        import protocol
        self.assertEqual(exactlane.TEMPLATE, protocol.EXACT_TEMPLATE)

    def test_program_and_solve(self):
        self.assertEqual(exactlane.solve(PROGRAM), ("18", "eggs_left = 16 - 3 - 4\nanswer = eggs_left * 2"))
        self.assertEqual(exactlane.solve("<think>\n</think>\nanswer = 1/3 + 1/6")[0], "0.5")
        for bad in ("A resposta é 18.", "```python\nimport os\n```", "```python\nanswer = 10 ** 10 ** 10\n```", ""):
            with self.subTest(bad=bad), self.assertRaises(Exception): exactlane.solve(bad)
        self.assertEqual(exactlane.base("exact:aurora-pro"), "aurora-pro"); self.assertEqual(exactlane.base("aurora-fast"), "aurora-fast")

    def test_router_authorises_the_underlying_model(self):
        m, d = router.choose(Q, lambda x: True, TABLE); self.assertEqual(m, "exact:aurora-pro")
        m, d = router.choose(Q, lambda x: x == "aurora-fast", TABLE)          # key limited to aurora-fast: never the pro lane
        self.assertEqual(m, "aurora-fast"); self.assertTrue(d.get("outside_route"))
        self.assertIn("exact:aurora-pro", router.candidates(TABLE))


class Conversation(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.calls, self.replies = [], []

        async def core(method, path, payload=None, principal="gw", timeout=None):
            self.calls.append(payload)
            text = self.replies.pop(0) if self.replies else "ok"
            return core_client.CoreResult(200, {"choices": [{"message": {"content": text}, "finish_reason": "stop"}],
                                                "usage": {"prompt_tokens": 5, "completion_tokens": 7, "total_tokens": 12}}, {"x-aurora-guardian": "ok"})
        self.pc = patch.object(core_client, "call", core); self.pt = patch.object(router, "load_table", lambda path=None: TABLE)
        self.pc.start(); self.pt.start()
        k, _ = keystore.create("X", scopes=["chat", "memory"], rate_chat=500)
        kf, _ = keystore.create("F", scopes=["chat"], rate_chat=500, models=["aurora-fast"])
        mk = lambda key: httpx.AsyncClient(transport=httpx.ASGITransport(app=app.app), base_url="http://t", headers={"Authorization": "Bearer " + key})
        self.cl, self.fast = mk(k), mk(kf)

    async def asyncTearDown(self):
        self.pc.stop(); self.pt.stop(); await self.cl.aclose(); await self.fast.aclose()

    async def send(self, cl, text, cid=None, **kw):
        cid = cid or (await cl.post("/v1/conversations", json={"mode": "auto"})).json()["id"]
        return cid, await cl.post("/v1/conversations/%s/messages" % cid, json=dict(content=text, **kw))

    async def test_first_math_turn_is_computed_exactly(self):
        self.replies = [PROGRAM]
        _, r = await self.send(self.cl, Q)
        self.assertEqual(r.status_code, 200, r.text); j = r.json()
        self.assertIn("**Resultado: 18**", j["content"]); self.assertIn("eggs_left = 16 - 3 - 4", j["content"])
        self.assertEqual(j["meta"]["lane"], "exact"); self.assertEqual(j["meta"]["exact"]["value"], "18")
        self.assertEqual(j["meta"]["model"], "aurora-pro"); self.assertEqual(j["meta"]["route"]["category"], "math")
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.calls[0]["messages"], [{"role": "user", "content": exactlane.prompt(Q)}])

    async def test_no_valid_program_falls_back_to_a_plain_reply(self):
        self.replies = ["Ganha 18 euros.", "A Ana ganha 18 euros por dia."]
        _, r = await self.send(self.cl, Q)
        j = r.json(); self.assertEqual(j["meta"]["lane"], "exact-fallback"); self.assertIn("fallback", j["meta"]["exact"])
        self.assertEqual(j["content"], "A Ana ganha 18 euros por dia."); self.assertEqual(len(self.calls), 2)
        self.assertEqual(j["usage"]["total_tokens"], 24)

    async def test_later_turn_and_memory_skip_the_exact_lane(self):
        cid, _ = await self.send(self.cl, "Olá, tudo bem?")
        self.calls.clear()
        _, r = await self.send(self.cl, Q, cid=cid)
        j = r.json(); self.assertNotIn("lane", j["meta"]); self.assertEqual(j["meta"]["route"]["exact_skipped"], "conversation has earlier turns")
        self.assertEqual(j["meta"]["model"], "aurora-pro")
        with patch("worker_client.run", side_effect=lambda op, **p: {"notes": []}):
            _, r = await self.send(self.cl, Q, memory=True)
        self.assertEqual(r.json()["meta"]["route"]["exact_skipped"], "personal memory requested")

    async def test_restricted_key_never_reaches_the_pro_model(self):
        _, r = await self.send(self.fast, Q)
        self.assertEqual(r.status_code, 200, r.text); self.assertEqual(r.json()["meta"]["model"], "aurora-fast")
        self.assertTrue(all(c["model"] != "aurora-pro" for c in self.calls))

    async def test_stream_request_gets_the_whole_exact_reply(self):
        self.replies = [PROGRAM]
        _, r = await self.send(self.cl, Q, stream=True)
        self.assertEqual(r.status_code, 200); self.assertEqual(r.headers.get("x-aurora-streaming"), "whole")
        events = [l[6:] for l in r.text.splitlines() if l.startswith("data: ")]
        done = json.loads(events[-1]); self.assertIn("**Resultado: 18**", done["content"]); self.assertEqual(done["meta"]["lane"], "exact")


if __name__ == "__main__":
    unittest.main()
