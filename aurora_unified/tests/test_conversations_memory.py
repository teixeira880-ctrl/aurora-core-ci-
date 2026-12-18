"""Personal memory in conversations ("memory": true). SIMULATED core and worker transport; the recall itself is the real,
deterministic worker.recall. Real-weights run: ops/e2e_memory_real.py."""
import json, os, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

_tmp = tempfile.TemporaryDirectory()
os.environ["AUA_DATA"] = str(Path(_tmp.name) / "data"); os.environ["AUA_LOGS"] = str(Path(_tmp.name) / "logs")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx, app, conversations as cv, core_client, keystore, worker, worker_client  # noqa: E402
from errors import ApiError  # noqa: E402


def tearDownModule():
    app.log.removeHandler(app._h); app._h.close(); cv.reset_for_tests(); _tmp.cleanup()


class Memory(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.calls, self.store, self.worker_calls, self.worker_down = [], {}, [], False

        async def core(method, path, payload=None, principal="gw", timeout=None):
            self.calls.append(payload)
            return core_client.CoreResult(200, {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
                                                "usage": {"prompt_tokens": 3, "completion_tokens": 1, "total_tokens": 4}}, {"x-aurora-guardian": "ok"})

        async def wrun(op, **p):
            self.worker_calls.append((op, p))
            if self.worker_down: raise ApiError(503, "server_overloaded", "Engine worker unavailable")
            notes = self.store.setdefault(p["owner"], {})
            if p["action"] == "put": notes[p["name"]] = p["text"]; return {"stored": p["name"]}
            if p["action"] == "recall":
                if not notes: return {"status": "abstained", "notes": []}
                return worker.recall(notes, p["query"], p["limit"])
            raise AssertionError(p["action"])
        self.pc = patch.object(core_client, "call", core); self.pw = patch.object(worker_client, "run", wrun)
        self.pc.start(); self.pw.start()
        km, _ = keystore.create("M", scopes=["chat", "memory"], rate_chat=500); kn, _ = keystore.create("N", scopes=["chat"], rate_chat=500)
        ko, _ = keystore.create("O", scopes=["chat", "memory"], rate_chat=500)
        mk = lambda k: httpx.AsyncClient(transport=httpx.ASGITransport(app=app.app), base_url="http://t", headers={"Authorization": "Bearer " + k})
        self.m, self.n, self.o = mk(km), mk(kn), mk(ko)

    async def asyncTearDown(self):
        self.pc.stop(); self.pw.stop()
        for c in (self.m, self.n, self.o): await c.aclose()

    async def conv(self, cl): return (await cl.post("/v1/conversations", json={})).json()["id"]

    async def say(self, cl, cid, text, **kw):
        return await cl.post("/v1/conversations/%s/messages" % cid, json=dict(content=text, **kw))

    async def test_explicit_request_stores_and_a_later_conversation_recalls(self):
        r = await self.say(self.m, await self.conv(self.m), "Lembra-te de que o meu cão se chama Rex e é um labrador.", memory=True)
        self.assertEqual(r.status_code, 200, r.text); self.assertTrue(r.json()["meta"]["memory_stored"].startswith("nota-"))
        self.assertIn("o meu cão se chama Rex e é um labrador.", list(self.store.values())[0].values())
        r = await self.say(self.m, await self.conv(self.m), "Como se chama o meu cão?", memory=True)
        self.assertEqual(len(r.json()["meta"]["memory_used"]), 1)
        sysmsg = self.calls[-1]["messages"][0]; self.assertEqual(sysmsg["role"], "system"); self.assertIn("Rex", sysmsg["content"])
        self.assertIn("memória pessoal", sysmsg["content"])

    async def test_nothing_stored_or_recalled_without_opt_in(self):
        await self.say(self.m, await self.conv(self.m), "Lembra-te de que gosto de café.")
        self.assertEqual(self.worker_calls, []); self.assertEqual(self.store, {})

    async def test_no_silent_extraction(self):
        await self.say(self.m, await self.conv(self.m), "O meu cão chama-se Rex.", memory=True)
        self.assertEqual([p["action"] for _, p in self.worker_calls], ["recall"])          # only an explicit request stores

    async def test_scope_checked_before_anything_is_written(self):
        cid = await self.conv(self.n)
        r = await self.say(self.n, cid, "Lembra-te de que x y z.", memory=True)
        self.assertEqual((r.status_code, r.json()["error"]["code"]), (403, "permission_denied"))
        self.assertEqual((await self.n.get("/v1/conversations/" + cid)).json()["messages"], []); self.assertEqual(self.worker_calls, [])

    async def test_bad_flag_and_engineering_mode(self):
        cid = await self.conv(self.m)
        self.assertEqual((await self.say(self.m, cid, "x", memory="yes")).status_code, 400)
        self.assertEqual((await self.say(self.m, cid, "x", memory=True, mode="engineering")).status_code, 400)

    async def test_memory_is_per_owner(self):
        await self.say(self.m, await self.conv(self.m), "Lembra-te de que a password do wifi do estaleiro é segredo123.", memory=True)
        r = await self.say(self.o, await self.conv(self.o), "Qual é a password do wifi do estaleiro?", memory=True)
        self.assertNotIn("memory_used", r.json()["meta"]); self.assertNotIn("segredo123", json.dumps(self.calls[-1]))
        owners = {p["owner"] for _, p in self.worker_calls}; self.assertEqual(len(owners), 2)

    async def test_worker_failure_does_not_fail_the_reply(self):
        self.worker_down = True
        r = await self.say(self.m, await self.conv(self.m), "Lembra-te de que amanhã há betonagem.", memory=True)
        self.assertEqual(r.status_code, 200); self.assertEqual([e.split(":")[0] for e in r.json()["meta"]["memory_errors"]], ["store failed", "recall failed"])

    async def test_streamed_reply_uses_memory_too(self):
        import contextlib
        sent = []

        @contextlib.asynccontextmanager
        async def fake_stream(path, payload, principal="gw", c=None):
            sent.append(payload)
            async def frames():
                yield {"choices": [{"delta": {"content": "Rex"}, "finish_reason": None}]}
                yield {"choices": [{"delta": {}, "finish_reason": "stop"}]}
                yield {"choices": [], "usage": {"prompt_tokens": 5, "completion_tokens": 1}}; yield {"done": True}
            yield frames()
        await self.say(self.m, await self.conv(self.m), "Lembra-te de que o meu cão se chama Rex.", memory=True)
        with patch.object(core_client, "stream", fake_stream):
            r = await self.say(self.m, await self.conv(self.m), "Como se chama o meu cão?", memory=True, stream=True)
        self.assertEqual(r.status_code, 200); self.assertIn("Rex", sent[-1]["messages"][0]["content"])
        self.assertIn("memory_used", r.text)


if __name__ == "__main__":
    unittest.main()
