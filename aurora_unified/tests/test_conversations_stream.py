"""Streamed conversation replies (stream: true) through the real gateway ASGI app, auth, lane and accounting.
SIMULATED core (core_client.stream patched to yield OpenAI-style chunk frames): no model inference here. The real-weights
run, with time to first token and the abort counter of the inference server, is ops/e2e_stream_real.py.
Run: python -B -m unittest discover -s aurora_unified/tests -p 'test_conversations_stream.py'"""
import asyncio, contextlib, json, os, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

_tmp = tempfile.TemporaryDirectory()
os.environ["AUA_DATA"] = str(Path(_tmp.name) / "data"); os.environ["AUA_LOGS"] = str(Path(_tmp.name) / "logs")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx, app, conversations as cv, core_client, keystore, lane  # noqa: E402
from errors import ApiError  # noqa: E402


def tearDownModule():
    app.log.removeHandler(app._h); app._h.close(); cv.reset_for_tests(); _tmp.cleanup()


def events(text):
    out = []
    for block in text.strip().split("\n\n"):
        ev = dict(l.split(": ", 1) for l in block.splitlines() if ": " in l)
        out.append((ev["event"], json.loads(ev["data"])))
    return out


class Stream(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.payloads = []; self.script = None; self.closed = 0; self.pre = None; self.lane_busy = []

        @contextlib.asynccontextmanager
        async def fake(path, payload, principal="gw", c=None):
            self.payloads.append(payload)
            if self.pre: raise self.pre
            async def frames():
                for f in self.script:
                    if f == "hang": await asyncio.sleep(3600)
                    yield f
            try: yield frames()
            finally: self.closed += 1
        self.p = patch.object(core_client, "stream", fake); self.p.start()
        k, self.kid = keystore.create("S", rate_chat=500)
        self.c = httpx.AsyncClient(transport=httpx.ASGITransport(app=app.app), base_url="http://t", headers={"Authorization": "Bearer " + k})
        self.cid = (await self.c.post("/v1/conversations", json={})).json()["id"]

    async def asyncTearDown(self):
        self.p.stop(); await self.c.aclose()

    @staticmethod
    def chunks(*words, usage=(7, 3)):
        fs = [{"choices": [{"delta": {"content": w}, "finish_reason": None}]} for w in words]
        fs.append({"choices": [{"delta": {}, "finish_reason": "stop"}]})
        fs.append({"choices": [], "usage": {"prompt_tokens": usage[0], "completion_tokens": usage[1]}}); fs.append({"done": True})
        return fs

    async def send(self, text, **kw):
        return await self.c.post("/v1/conversations/%s/messages" % self.cid, json=dict(content=text, stream=True, **kw))

    async def test_deltas_done_and_stored_reply(self):
        self.script = self.chunks("Olá", ", ", "mundo")
        r = await self.send("Oi"); self.assertEqual(r.status_code, 200, r.text)
        self.assertEqual(r.headers["x-aurora-streaming"], "tokens"); self.assertTrue(r.headers["content-type"].startswith("text/event-stream"))
        ev = events(r.text)
        self.assertEqual([e for e, _ in ev], ["message.start", "message.delta", "message.delta", "message.delta", "message.done"])
        self.assertEqual("".join(d["text"] for e, d in ev if e == "message.delta"), "Olá, mundo")
        done = ev[-1][1]; self.assertEqual(done["content"], "Olá, mundo"); self.assertEqual(done["usage"]["total_tokens"], 10)
        g = (await self.c.get("/v1/conversations/" + self.cid)).json()
        last = [m for m in g["messages"] if m["id"] == done["message_id"]][0]
        self.assertEqual((last["status"], last["content"]), ("complete", "Olá, mundo")); self.assertEqual(g["leaf_id"], done["message_id"])
        self.assertEqual(self.closed, 1)
        self.assertNotIn("stream", self.payloads[0])

    async def test_tokens_are_accounted_from_the_usage_frame(self):
        before = app.ledger.consumed(self.kid)["day_tokens"]
        self.script = self.chunks("a", usage=(11, 4)); await self.send("x")
        self.assertEqual(app.ledger.consumed(self.kid)["day_tokens"], before + 15)

    async def test_core_error_frame_keeps_partial_as_failed_and_out_of_context(self):
        self.script = [{"choices": [{"delta": {"content": "meio"}}]}, {"error": {"code": "INTER_TOKEN_TIMEOUT"}}]
        ev = events((await self.send("pergunta 1")).text)
        self.assertEqual(ev[-1][0], "error"); self.assertEqual(ev[-1][1]["error"]["code"], "INTER_TOKEN_TIMEOUT")
        self.assertEqual(ev[-1][1]["status"], "failed")
        g = (await self.c.get("/v1/conversations/" + self.cid)).json()
        part = [m for m in g["messages"] if m["role"] == "assistant"][0]; self.assertEqual((part["status"], part["content"]), ("failed", "meio"))
        self.assertTrue(part["meta"]["usage_estimated"]); self.assertEqual(part["meta"]["usage"]["completion_tokens"], 1)
        self.script = self.chunks("ok"); r = await self.send("pergunta 2")      # default parent skips the interrupted turn
        self.assertEqual([(m["role"], m["content"]) for m in self.payloads[-1]["messages"]], [("user", "pergunta 2")])
        self.assertEqual(events(r.text)[-1][0], "message.done")
        r = await self.c.post("/v1/conversations/%s/messages" % self.cid, json={"content": "x", "parent_id": part["id"]})
        self.assertEqual(r.status_code, 400)                                     # cannot build on an interrupted reply
        self.script = self.chunks("de novo")                                    # but it can be regenerated
        r = await self.c.post("/v1/conversations/%s/regenerate" % self.cid, json={"message_id": part["id"], "stream": True})
        self.assertEqual(events(r.text)[-1][1]["content"], "de novo")
        self.assertEqual([(m["role"], m["content"]) for m in self.payloads[-1]["messages"]], [("user", "pergunta 1")])
        exp = (await self.c.get("/v1/conversations/%s/export" % self.cid)).json()
        self.assertIn(("failed", "meio"), [(m["status"], m["content"]) for m in exp["messages"]])

    async def test_stream_ending_without_done_is_failed(self):
        self.script = [{"choices": [{"delta": {"content": "x"}}]}]
        ev = events((await self.send("q")).text); self.assertEqual(ev[-1][1]["error"]["code"], "CORE_STREAM_INCOMPLETE")

    async def test_error_before_first_token_is_plain_json_and_stores_nothing(self):
        self.pre = ApiError(503, "server_overloaded", "Aurora core unavailable", {"Retry-After": "10"})
        r = await self.send("q"); self.assertEqual(r.status_code, 503); self.assertEqual(r.json()["error"]["code"], "server_overloaded")
        g = (await self.c.get("/v1/conversations/" + self.cid)).json()
        self.assertEqual([m["role"] for m in g["messages"]], ["user"])

    async def test_client_leaving_cancels_the_core_stream_and_keeps_the_partial(self):
        """Raw ASGI call so the disconnect arrives as a real server delivers it (http.disconnect on receive)."""
        self.script = [{"choices": [{"delta": {"content": "parcial"}}]}, "hang"]
        body = json.dumps({"content": "q", "stream": True}).encode(); got_delta = asyncio.Event(); sent = []
        scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "POST", "scheme": "http",
                 "path": "/v1/conversations/%s/messages" % self.cid, "raw_path": b"", "query_string": b"", "root_path": "",
                 "headers": [(b"host", b"t"), (b"content-type", b"application/json"), (b"authorization", self.c.headers["authorization"].encode())],
                 "client": ("127.0.0.1", 1), "server": ("t", 80)}
        first = [True]
        async def receive():
            if first[0]: first[0] = False; return {"type": "http.request", "body": body, "more_body": False}
            await got_delta.wait(); return {"type": "http.disconnect"}
        async def send(m):
            sent.append(m)
            if m["type"] == "http.response.body" and b"message.delta" in m.get("body", b""): got_delta.set()
        before = app.ledger.consumed(self.kid)["day_tokens"]
        await asyncio.wait_for(app.app(scope, receive, send), 5)
        self.assertEqual(self.closed, 1)
        self.assertGreater(app.ledger.consumed(self.kid)["day_tokens"], before)  # text was delivered: an estimate is charged
        owner = cv._q("SELECT owner FROM conversations WHERE id=?", (self.cid,))[0][0]
        a = [m for m in cv._msgs(owner, self.cid) if m["role"] == "assistant"]
        self.assertEqual([(m["status"], m["content"]) for m in a], [("cancelled", "parcial")])
        self.assertEqual(app._inflight[self.kid], 0)                            # the per-key slot is free again

    async def test_flags_are_validated(self):
        r = await self.send("q", **{"async": True}); self.assertEqual(r.status_code, 400)
        r = await self.c.post("/v1/conversations/%s/messages" % self.cid, json={"content": "q", "stream": "yes"}); self.assertEqual(r.status_code, 400)
        self.assertEqual(self.payloads, [])

    async def test_engineering_mode_streams_the_whole_answer_once(self):
        async def orch(c, b): return {"answer": "resultado determinístico", "plan": ["calc"], "status": "ok", "deterministic": True}
        with patch.object(app, "_orchestrate", orch):
            r = await self.send("calcula", mode="engineering")
        if r.status_code == 403: self.skipTest("test key lacks the orchestrate scope")
        self.assertEqual(r.headers["x-aurora-streaming"], "whole")
        ev = events(r.text); self.assertEqual([e for e, _ in ev], ["message.start", "message.delta", "message.done"])
        self.assertEqual(ev[1][1]["text"], "resultado determinístico"); self.assertEqual(self.payloads, [])


if __name__ == "__main__": unittest.main()
