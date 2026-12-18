"""Conversations (chat history with branches) through the real gateway ASGI app, auth and accounting.
SIMULATED core (core_client.call patched): no model inference here; the real-weights run is ops/e2e_conversations_real.py.
  - isolation: key B gets the same 404 as for a missing id on every route; list and search never show A's data;
  - edit and regenerate create branches, never overwrite; the context sent to the core is exactly the active path;
  - persistence across a reopen of the store; hard delete removes the messages;
  - token accounting applies to conversation replies (sync and background);
  - cancel of a background reply cancels the core call and stores no assistant message;
  - a key limited to some models cannot reach another one through a mode.
Run: python -B -m unittest discover -s aurora_unified/tests -p 'test_conversations.py'"""
import asyncio, os, sqlite3, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

_tmp = tempfile.TemporaryDirectory()
os.environ["AUA_DATA"] = str(Path(_tmp.name) / "data"); os.environ["AUA_LOGS"] = str(Path(_tmp.name) / "logs")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx, app, config, conversations as cv, core_client, keystore, tasks  # noqa: E402


def tearDownModule():
    app.log.removeHandler(app._h); app._h.close(); cv.reset_for_tests(); _tmp.cleanup()


class Conv(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.calls = []; self.delay = 0; self.cancelled = asyncio.Event()

        async def fake(method, path, payload=None, principal="gw", timeout=None):
            self.calls.append(payload)
            try:
                if self.delay: await asyncio.sleep(self.delay)
            except asyncio.CancelledError:
                self.cancelled.set(); raise
            n = len(self.calls)
            return core_client.CoreResult(200, {"choices": [{"message": {"content": "resposta %d" % n}, "finish_reason": "stop"}],
                                                "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}}, {"x-aurora-guardian": "ok"})
        self.p = patch.object(core_client, "call", fake); self.p.start()
        ka, self.kida = keystore.create("A", rate_chat=500); kb, self.kidb = keystore.create("B", rate_chat=500)
        kf, _ = keystore.create("F", rate_chat=500, models=["aurora-fast"])
        mk = lambda k: httpx.AsyncClient(transport=httpx.ASGITransport(app=app.app), base_url="http://t", headers={"Authorization": "Bearer " + k})
        self.a, self.b, self.f = mk(ka), mk(kb), mk(kf)

    async def asyncTearDown(self):
        self.p.stop()
        for c in (self.a, self.b, self.f): await c.aclose()

    async def new(self, cl=None, **kw):
        r = await (cl or self.a).post("/v1/conversations", json=kw); self.assertEqual(r.status_code, 201, r.text); return r.json()["id"]

    async def say(self, cid, text, cl=None, **kw):
        r = await (cl or self.a).post("/v1/conversations/%s/messages" % cid, json=dict(content=text, **kw)); return r

    async def test_send_persists_both_turns_and_sends_the_path_as_context(self):
        cid = await self.new(mode="reason", instructions="Responde em PT-PT.")
        r = await self.say(cid, "Olá Aurora"); self.assertEqual(r.status_code, 200, r.text); j = r.json()
        self.assertEqual(j["content"], "resposta 1"); self.assertEqual(j["meta"]["model"], "aurora-pro")
        r = await self.say(cid, "E agora?"); self.assertEqual(r.status_code, 200)
        ctx = self.calls[-1]["messages"]
        self.assertEqual(ctx[0]["role"], "system"); self.assertIn("Responde em PT-PT.", ctx[0]["content"]); self.assertIn("passo a passo", ctx[0]["content"])
        self.assertEqual([(m["role"], m["content"]) for m in ctx[1:]], [("user", "Olá Aurora"), ("assistant", "resposta 1"), ("user", "E agora?")])
        g = (await self.a.get("/v1/conversations/" + cid)).json()
        self.assertEqual(g["title"], "Olá Aurora"); self.assertEqual(len(g["messages"]), 4); self.assertEqual(len(g["path"]), 4)

    async def test_other_key_sees_exactly_what_a_missing_id_gets(self):
        cid = await self.new(); await self.say(cid, "segredo do A")
        g = (await self.a.get("/v1/conversations/" + cid)).json(); mid = g["path"][-1]
        missing = "conv_" + "0" * 20
        for method, url, body in (("GET", "/v1/conversations/%s", None), ("DELETE", "/v1/conversations/%s", None), ("GET", "/v1/conversations/%s/export", None),
                                  ("POST", "/v1/conversations/%s", {"title": "x"}), ("POST", "/v1/conversations/%s/messages", {"content": "x"}),
                                  ("POST", "/v1/conversations/%s/regenerate", {"message_id": mid})):
            rb = await self.b.request(method, url % cid, json=body); rm = await self.b.request(method, url % missing, json=body)
            self.assertEqual((rb.status_code, rb.json()["error"]["code"]), (404, "not_found"), (method, url))
            self.assertEqual((rb.status_code, rb.json()["error"]), (rm.status_code, rm.json()["error"]), (method, url))
        for q in ("", "segredo"):
            self.assertEqual((await self.b.get("/v1/conversations", params={"q": q})).json()["data"], [])
        bcid = await self.new(self.b)                    # B cannot graft A's message into its own conversation
        r = await self.say(bcid, "x", self.b, parent_id=mid); self.assertEqual(r.status_code, 400)
        r = await self.b.post("/v1/conversations/" + bcid, json={"leaf_id": mid}); self.assertEqual(r.status_code, 400)
        self.assertEqual(len((await self.a.get("/v1/conversations/" + cid)).json()["messages"]), 2)   # A's data untouched

    async def test_edit_and_regenerate_branch_without_overwriting(self):
        cid = await self.new()
        u1 = (await self.say(cid, "pergunta 1")).json(); u2 = (await self.say(cid, "pergunta 2")).json()
        # edit "pergunta 2": a new user message under the same parent (u1's answer)
        e = (await self.say(cid, "pergunta 2 editada", parent_id=u1["message_id"])).json()
        self.assertEqual([m["content"] for m in self.calls[-1]["messages"]], ["pergunta 1", "resposta 1", "pergunta 2 editada"])
        # regenerate the edited answer: an assistant sibling; the old answer is not in the context
        r = await self.a.post("/v1/conversations/%s/regenerate" % cid, json={"message_id": e["message_id"]}); self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual([m["content"] for m in self.calls[-1]["messages"]], ["pergunta 1", "resposta 1", "pergunta 2 editada"])
        g = (await self.a.get("/v1/conversations/" + cid)).json()
        self.assertEqual(len(g["messages"]), 7)                               # nothing overwritten
        self.assertEqual([m for m in g["messages"] if m["id"] == u2["message_id"]][0]["content"], "resposta 2")
        sib = [m for m in g["messages"] if m["parent_id"] == e["user_message_id"]]
        self.assertEqual(len(sib), 2)
        # switch back to the first branch
        g2 = (await self.a.post("/v1/conversations/" + cid, json={"leaf_id": u2["message_id"]})).json()
        self.assertEqual([next(m["content"] for m in g2["messages"] if m["id"] == i) for i in g2["path"]], ["pergunta 1", "resposta 1", "pergunta 2", "resposta 2"])
        r = await self.say(cid, "x", parent_id=e["user_message_id"]); self.assertEqual(r.status_code, 400)   # user after user refused

    async def test_survives_reopen_and_delete_is_real(self):
        cid = await self.new(); await self.say(cid, "guardar isto")
        cv.reset_for_tests()                                                   # close and reopen the SQLite store
        g = (await self.a.get("/v1/conversations/" + cid)).json(); self.assertEqual(g["messages"][0]["content"], "guardar isto")
        self.assertEqual(len((await self.a.get("/v1/conversations", params={"q": "guardar"})).json()["data"]), 1)
        self.assertEqual((await self.a.delete("/v1/conversations/" + cid)).status_code, 200)
        db = sqlite3.connect(str(config.DATA / "conversations.db"))
        self.assertEqual(db.execute("SELECT COUNT(*) FROM messages WHERE conv_id=?", (cid,)).fetchone()[0], 0); db.close()
        for f in config.DATA.glob("conversations.db*"):                       # secure_delete + WAL checkpoint: no plaintext left on disk
            self.assertFalse(b"guardar isto" in f.read_bytes(), f.name)
        self.assertEqual((await self.a.get("/v1/conversations/" + cid)).status_code, 404)

    async def test_tokens_are_accounted(self):
        before = app.ledger.consumed(self.kida)["day_tokens"]
        cid = await self.new(); await self.say(cid, "conta")
        self.assertEqual(app.ledger.consumed(self.kida)["day_tokens"], before + 15)
        r = await self.say(cid, "conta em fundo", **{"async": True}); self.assertEqual(r.status_code, 202)
        tid = r.json()["id"]
        for _ in range(50):
            if (await self.a.get("/v1/tasks/" + tid)).json()["status"] == "completed": break
            await asyncio.sleep(0.02)
        self.assertEqual(app.ledger.consumed(self.kida)["day_tokens"], before + 30)

    async def test_cancel_stops_the_core_call_and_stores_no_reply(self):
        cid = await self.new(); self.delay = 5
        r = await self.say(cid, "demora", **{"async": True}); self.assertEqual(r.status_code, 202); tid = r.json()["id"]
        await asyncio.sleep(0.1)
        r = await self.a.delete("/v1/tasks/" + tid); self.assertEqual(r.json()["status"], "cancelled")
        await asyncio.wait_for(self.cancelled.wait(), 2)
        g = (await self.a.get("/v1/conversations/" + cid)).json()
        self.assertEqual([m["role"] for m in g["messages"]], ["user"])        # the question stays; no partial answer
        self.delay = 0                                                         # the question can be answered again
        r = await self.a.post("/v1/conversations/%s/regenerate" % cid, json={"message_id": g["messages"][0]["id"]}); self.assertEqual(r.status_code, 200)

    async def test_mode_cannot_escape_a_model_restricted_key(self):
        cid = await self.new(self.f)
        r = await self.say(cid, "x", self.f, mode="reason"); self.assertEqual((r.status_code, r.json()["error"]["code"]), (403, "model_not_allowed"))
        self.assertEqual((await self.f.get("/v1/conversations/" + cid)).json()["messages"], [])   # refused: nothing written
        r = await self.say(cid, "x", self.f, mode="fast"); self.assertEqual(r.status_code, 200, r.text)

    async def test_auto_routes_only_to_models_the_key_allows(self):
        # mode auto: the Model Router picks among the models this key may use (router.py); it never widens the key
        cid = await self.new(self.f)
        r = await self.say(cid, "Olá", self.f); self.assertEqual(r.status_code, 200, r.text)
        j = r.json(); self.assertEqual(j["meta"]["model"], "aurora-fast")
        self.assertEqual(j["meta"]["route"]["category"], "chat"); self.assertIn("aurora-pro", j["meta"]["route"].get("policy_skipped", []))
        ke, _ = keystore.create("E", rate_chat=500, models=["aurora-embed-m3"])
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app.app), base_url="http://t", headers={"Authorization": "Bearer " + ke}) as e:
            cid = (await e.post("/v1/conversations", json={})).json()["id"]
            r = await e.post("/v1/conversations/%s/messages" % cid, json={"content": "x"})
            self.assertEqual((r.status_code, r.json()["error"]["code"]), (403, "model_not_allowed"))
            self.assertEqual((await e.get("/v1/conversations/" + cid)).json()["messages"], [])   # refused before anything is written

    async def test_auto_records_the_route_decision(self):
        cid = await self.new()
        r = await self.say(cid, "def soma(a, b): como corrijo este erro?"); j = r.json()
        self.assertEqual(j["meta"]["route"]["category"], "code"); self.assertEqual(j["meta"]["route"]["router"], "aurora-router/1")
        g = (await self.a.get("/v1/conversations/" + cid)).json()
        self.assertEqual(g["messages"][-1]["meta"]["route"]["category"], "code")   # stored with the message, auditable later

    async def test_failed_or_cancelled_reply_does_not_strand_the_conversation(self):
        cid = await self.new()
        orig = core_client.call
        async def broken(*a, **k): return core_client.CoreResult(500, {"error": "x"}, {})
        with patch.object(core_client, "call", broken):
            r = await self.say(cid, "primeira"); self.assertEqual(r.status_code, 502)
        r = await self.say(cid, "primeira de novo"); self.assertEqual(r.status_code, 200, r.text)    # default send replaces the unanswered one
        g = (await self.a.get("/v1/conversations/" + cid)).json()
        self.assertEqual([next(m["content"] for m in g["messages"] if m["id"] == i) for i in g["path"]], ["primeira de novo", "resposta 1"])
        self.delay = 5
        r = await self.say(cid, "longa", **{"async": True}); tid = r.json()["id"]; await asyncio.sleep(0.1)
        await self.a.delete("/v1/tasks/" + tid); await asyncio.wait_for(self.cancelled.wait(), 2); self.delay = 0
        r = await self.say(cid, "depois do cancelamento"); self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual([m["content"] for m in self.calls[-1]["messages"]], ["primeira de novo", "resposta 1", "depois do cancelamento"])

    async def test_long_path_is_trimmed_to_the_character_budget(self):
        cid = await self.new(instructions="I" * 50)
        old = cv.MAX_CTX_CHARS; cv.MAX_CTX_CHARS = 400
        try:
            for i in range(6): r = await self.say(cid, ("pergunta %d " % i) + "x" * 80); self.assertEqual(r.status_code, 200)
            ctx = self.calls[-1]["messages"]
            self.assertLessEqual(sum(len(m["content"]) for m in ctx), 400)
            self.assertEqual(ctx[-1]["content"][:10], "pergunta 5"); self.assertEqual(ctx[0]["role"], "system")
            self.assertGreater(r.json()["meta"]["context_dropped_turns"], 0)
        finally: cv.MAX_CTX_CHARS = old

    async def test_create_and_update_do_not_use_the_chat_rate(self):
        k, kid = keystore.create("slow", rate_chat=2)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app.app), base_url="http://t", headers={"Authorization": "Bearer " + k}) as s:
            ids = []
            for _ in range(8):
                r = await s.post("/v1/conversations", json={}); self.assertEqual(r.status_code, 201, r.text); ids.append(r.json()["id"])
            for i in ids: self.assertEqual((await s.post("/v1/conversations/" + i, json={"title": "t"})).status_code, 200)
            self.assertEqual(app.ledger.consumed(kid)["day_requests"], 0)
            codes = [(await s.post("/v1/conversations/%s/messages" % ids[0], json={"content": "x%d" % n})).status_code for n in range(3)]
            self.assertEqual(codes[:2], [200, 200]); self.assertEqual(codes[2], 429)                    # generation is still rate limited

    async def test_export_contains_the_whole_tree(self):
        cid = await self.new(); u = (await self.say(cid, "a")).json(); await self.a.post("/v1/conversations/%s/regenerate" % cid, json={"message_id": u["message_id"]})
        e = (await self.a.get("/v1/conversations/%s/export" % cid)).json()
        self.assertEqual(e["object"], "conversation.export"); self.assertEqual(len(e["messages"]), 3); self.assertEqual(e["id"], cid)

    async def test_input_validation(self):
        cid = await self.new()
        self.assertEqual((await self.say(cid, "   ")).status_code, 400)
        self.assertEqual((await self.say(cid, "x", mode="turbo")).status_code, 400)
        self.assertEqual((await self.say(cid, "x" * (cv.MAX_CONTENT + 1))).status_code, 400)
        self.assertEqual((await self.a.post("/v1/conversations", json={"title": 5})).status_code, 400)
        self.assertEqual((await self.a.get("/v1/conversations/conv_bad")).status_code, 404)


if __name__ == "__main__":
    unittest.main()
