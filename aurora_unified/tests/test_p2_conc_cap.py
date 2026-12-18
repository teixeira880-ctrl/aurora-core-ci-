"""Per-key concurrency cap (max_conc) under concurrent requests whose bodies arrive slowly. Regression for the Gate B CI
failure on d26e770 (PR #2 branch, CI run 47373642687; "per-key concurrency cap (max_conc=1) -> one 429" got {0: 200, 1: 200} on both attempts; per-check
log in the job artifact). Cause: Guard checked _inflight BEFORE awaiting the request body and incremented it AFTER, so two
requests could both pass the check (time-of-check/time-of-use). The inner app here is held open until released, so the
test is deterministic: with max_conc=1 exactly one request may reach it. Run:
python -B -m unittest discover -s aurora_unified/tests -p 'test_p2_*.py'"""
import asyncio, json, unittest
import p2_env  # noqa: F401  (must precede gateway imports)
import httpx
import keystore


class ConcurrencyCapTOCTOU(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app as appmod
        cls.appmod = appmod
        cls.key, _ = keystore.create("p2-conc", scopes=["chat"], rate_chat=1000, max_conc=1)
        cls.qkey, _ = keystore.create("p2-quota", scopes=["chat"], rate_chat=1000, max_conc=10, daily_requests=1)

    def _two_slow(self, key):
        inside, release = [], asyncio.Event()

        async def held(scope, receive, send):
            if scope["type"] != "http": return
            inside.append(scope["path"])
            await release.wait()
            await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json")]})
            await send({"type": "http.response.body", "body": b"{}"})

        async def slow_body():
            yield b'{"model": "aurora-fast", '
            await asyncio.sleep(0.3)
            yield b'"messages": [{"role": "user", "content": "x"}]}'

        async def go():
            guard = self.appmod.Guard(held)
            t = httpx.ASGITransport(app=guard, client=("127.0.0.1", 1))
            async with httpx.AsyncClient(transport=t, base_url="http://gw", timeout=10) as c:
                h = {"Authorization": "Bearer " + key, "content-type": "application/json"}
                tasks = [asyncio.create_task(c.post("/v1/chat/completions", content=slow_body(), headers=h)) for _ in range(2)]
                for _ in range(100):
                    await asyncio.sleep(0.02)
                    if len(inside) + sum(1 for x in tasks if x.done()) >= 2: break
                entered = len(inside)
                release.set()
                rs = await asyncio.gather(*tasks)
                return entered, sorted(r.status_code for r in rs), [r.json().get("error", {}).get("code") for r in rs if r.status_code != 200]
        return asyncio.run(go())

    def test_daily_request_quota_holds_under_concurrent_slow_bodies(self):
        """genesis: daily_requests=1, max_conc=10 -> two simultaneous slow requests: exactly one reaches the app (quota TOCTOU)."""
        entered, codes, errs = self._two_slow(self.qkey)
        self.assertEqual(entered, 1, "daily_requests=1 but %d requests reached the app" % entered)
        self.assertEqual(codes, [200, 429]); self.assertEqual(errs, ["daily_request_limit_exceeded"])

    def test_slow_bodies_cannot_both_pass_the_cap(self):
        inside, release = [], asyncio.Event()

        async def held(scope, receive, send):            # stands in for the routed app: stays busy until released
            if scope["type"] != "http": return
            inside.append(scope["path"])
            await release.wait()
            await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json")]})
            await send({"type": "http.response.body", "body": b"{}"})

        async def slow_body():
            yield b'{"model": "aurora-fast", '
            await asyncio.sleep(0.3)
            yield b'"messages": [{"role": "user", "content": "x"}]}'

        async def go():
            guard = self.appmod.Guard(held)
            t = httpx.ASGITransport(app=guard, client=("127.0.0.1", 1))
            async with httpx.AsyncClient(transport=t, base_url="http://gw", timeout=10) as c:
                h = {"Authorization": "Bearer " + self.key, "content-type": "application/json"}
                tasks = [asyncio.create_task(c.post("/v1/chat/completions", content=slow_body(), headers=h)) for _ in range(2)]
                for _ in range(100):                     # wait until both requests are decided (one inside, one answered or both inside)
                    await asyncio.sleep(0.02)
                    if len(inside) + sum(1 for x in tasks if x.done()) >= 2: break
                entered = len(inside)
                release.set()
                codes = sorted(r.status_code for r in await asyncio.gather(*tasks))
                return entered, codes

        entered, codes = asyncio.run(go())
        self.assertEqual(entered, 1, "max_conc=1 but %d requests reached the app concurrently" % entered)
        self.assertEqual(codes, [200, 429])
        self.assertEqual(self.appmod._inflight[keystore.verify(self.key)["id"]], 0, "slot must be released after both requests")


if __name__ == "__main__":
    unittest.main()
