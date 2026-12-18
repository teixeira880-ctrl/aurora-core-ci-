"""Guardian streaming lane (server/v888_guardian.py), in process, around a SCRIPTED inner app (no inference, no Ollama).
Checks: valid frames pass through in order and as they arrive; an invalid or oversized frame ends the stream with an
in-band GUARDIAN_STREAM_INVALID error and is never forwarded; a client disconnect cancels the inner app; the single
inference slot is free again after every case (several cancels in a row included).
Run: python -B -m unittest ops/test_guardian_stream.py"""
import asyncio, json, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from server import v888_guardian as g  # noqa: E402

PATH = "/v1/core/chat/stream"
def frame(obj): return ("data: " + (obj if isinstance(obj, str) else json.dumps(obj)) + "\n\n").encode()
CHUNK = frame({"choices": [{"delta": {"content": "a"}}]})


def inner(script, cancelled):
    async def app(scope, receive, send):
        await receive()
        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"text/event-stream")]})
        try:
            for item in script:
                if item == "hang": await asyncio.sleep(3600)
                await send({"type": "http.response.body", "body": item, "more_body": True})
            await send({"type": "http.response.body", "body": b"", "more_body": False})
        except asyncio.CancelledError:
            cancelled.set(); raise
    return app


async def call(script, leave_after=None):
    cancelled = asyncio.Event(); sent = []; gone = asyncio.Event(); first = [True]
    body = json.dumps({"model": "aurora-fast", "messages": []}).encode()
    scope = {"type": "http", "method": "POST", "path": PATH, "headers": [(b"content-length", str(len(body)).encode())]}
    async def receive():
        if first[0]: first[0] = False; return {"type": "http.request", "body": body, "more_body": False}
        await gone.wait(); return {"type": "http.disconnect"}
    async def send(m):
        sent.append(m)
        if leave_after and m["type"] == "http.response.body" and sum(x["type"] == "http.response.body" for x in sent) >= leave_after: gone.set()
    await asyncio.wait_for(g.Guardian(inner(script, cancelled))(scope, receive, send), 10)
    return sent, cancelled.is_set()


def body(sent): return b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")


class GuardianStream(unittest.IsolatedAsyncioTestCase):
    def tearDown(self): self.assertEqual(g.SCHED.active, 0, "inference slot not released")

    async def test_valid_stream_passes_in_order_with_guardian_headers(self):
        sent, _ = await call([CHUNK, CHUNK, frame({"choices": [], "usage": {"prompt_tokens": 1}}), frame("[DONE]")])
        hdr = dict(sent[0]["headers"]); self.assertEqual(hdr[b"x-aurora-guardian"], b"not_fact_checked")
        self.assertEqual(body(sent), CHUNK * 2 + frame({"choices": [], "usage": {"prompt_tokens": 1}}) + frame("[DONE]"))
        self.assertGreaterEqual(sum(m["type"] == "http.response.body" for m in sent), 4)   # forwarded frame by frame, not buffered

    async def test_invalid_frames_end_with_in_band_error_and_are_not_forwarded(self):
        for bad in (b"event: x\n\n", frame({"no": "choices"}), frame([1]), b"data: {not json\n\n", frame({"choices": []}), frame("[DONE]") + CHUNK):
            sent, _ = await call([CHUNK, bad])
            out = body(sent)
            self.assertTrue(out.startswith(CHUNK), bad)
            self.assertIn(b"GUARDIAN_STREAM_INVALID", out, bad)
            if bad != frame("[DONE]") + CHUNK: self.assertNotIn(bad, out)
            self.assertFalse(sent[-1].get("more_body", False))

    async def test_frame_split_across_messages_is_forwarded_only_when_complete_and_valid(self):
        good = frame({"choices": [{"delta": {"content": "ok"}}]})
        sent, _ = await call([CHUNK, good[:10], good[10:], frame("[DONE]")])
        self.assertEqual(body(sent), CHUNK + good + frame("[DONE]"))
        bad = b'data: {"choices": "not a list"}\n\n'
        sent, _ = await call([CHUNK, bad[:24], bad[24:]])
        out = body(sent); self.assertIn(b"GUARDIAN_STREAM_INVALID", out); self.assertNotIn(b"not a list", out)
        sent, _ = await call([CHUNK, good[:-4]])                          # stream ends inside a frame
        out = body(sent); self.assertIn(b"GUARDIAN_STREAM_INVALID", out); self.assertNotIn(b'"ok"', out)

    async def test_oversized_frame_is_refused(self):
        sent, _ = await call([CHUNK, b"data: " + b"x" * (g.MAX_STREAM_FRAME + 10)])
        self.assertIn(b"GUARDIAN_STREAM_INVALID", body(sent)); self.assertNotIn(b"xxxx", body(sent))

    async def test_disconnects_cancel_inner_app_and_free_the_slot_each_time(self):
        before = g.COUNTS["cancelled"]
        for _ in range(5):
            sent, cancelled = await call([CHUNK, "hang"], leave_after=1)
            self.assertTrue(cancelled); self.assertEqual(g.SCHED.active, 0)
        self.assertEqual(g.COUNTS["cancelled"] - before, 5)
        sent, _ = await call([CHUNK, frame("[DONE]")])                    # next request is served at once
        self.assertTrue(body(sent).endswith(frame("[DONE]")))


if __name__ == "__main__": unittest.main()
