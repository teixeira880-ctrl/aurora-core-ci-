"""Stage B (F04): workload isolation. Runs the REAL core Guardian (server/v888_guardian.py) and the REAL gateway Lane in-process,
around tiny ASGI apps. No network, no model: the 'inference' handler simply waits on an event, so it stands for a slow model."""
import asyncio, importlib, json, sys, time, unittest
import p2_env  # noqa: F401  (isolated AUA_DATA/AUA_LOGS; must be first)
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))
import httpx  # noqa: E402


def fresh_guardian():
    import server.v888_guardian as g
    return importlib.reload(g)          # fresh schedulers and counters per test


class Backend:
    """ASGI app behind the Guardian: /v1/chat/completions blocks until released; /v1/compute/concrete-volume answers at once."""
    def __init__(self): self.release = asyncio.Event(); self.inference_running = 0; self.seen = []

    async def __call__(self, scope, receive, send):
        msg = await receive(); body = json.loads(msg.get("body") or b"{}")
        if scope["path"] == "/v1/chat/completions":
            self.inference_running += 1
            try: await self.release.wait()
            finally: self.inference_running -= 1
            out = {"ok": True, "echo": body.get("i")}
        else:
            out = {"total": str(body.get("a", 0) * 2), "echo": body.get("i")}
        self.seen.append(scope["path"])
        raw = json.dumps(out).encode()
        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json")]})
        await send({"type": "http.response.body", "body": raw})


def client(app): return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://core")


class GuardianClasses(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.g = fresh_guardian(); self.back = Backend(); self.app = self.g.Guardian(self.back)

    def test_classification_is_an_explicit_allowlist(self):
        c = self.g.classify
        self.assertEqual(c("POST", "/v1/compute/concrete-volume"), "compute")
        for m, p in (("POST", "/v1/chat/completions"), ("POST", "/v1/embeddings"), ("POST", "/v1/core/ask"), ("POST", "/v1/scheduler/lease"),
                     ("POST", "/v1/v8/volume-from-text"), ("POST", "/v1/compute/unknown-future"), ("GET", "/v1/compute/concrete-volume"),
                     ("POST", "/v1/compute/concrete-volume/"), ("POST", "/v1/COMPUTE/concrete-volume")):
            self.assertEqual(c(m, p), "inference", (m, p))        # unknown or look-alike paths fall back to the conservative class

    async def test_compute_is_not_blocked_by_saturated_inference(self):
        cfg = self.g.CLASS_LIMITS["inference"]
        async with client(self.app) as c:
            # 1 running + a full inference queue (spread over principals to reach max_queue)
            chats = [asyncio.create_task(c.post("/v1/chat/completions", json={"i": i}, headers={"x-aurora-principal": "p%d" % (i % 3)}, timeout=60))
                     for i in range(1 + cfg["max_queue"])]
            for _ in range(100):
                if self.back.inference_running == 1 and self.g.SCHEDS["inference"].waiting() == cfg["max_queue"]: break
                await asyncio.sleep(0.01)
            self.assertEqual(self.back.inference_running, 1)
            self.assertEqual(self.g.SCHEDS["inference"].waiting(), cfg["max_queue"])
            overflow = await c.post("/v1/chat/completions", json={"i": 99}, headers={"x-aurora-principal": "p9"})
            self.assertEqual(overflow.status_code, 503)                                     # inference saturated: explicit refusal
            t = time.monotonic()
            calcs = await asyncio.gather(*[c.post("/v1/compute/concrete-volume", json={"a": n, "i": n}) for n in range(20)])
            took = time.monotonic() - t
            self.assertTrue(all(r.status_code == 200 for r in calcs))
            self.assertEqual([r.json()["echo"] for r in calcs], list(range(20)))           # each answer is its own request's
            self.assertEqual([r.json()["total"] for r in calcs], [str(n * 2) for n in range(20)])
            self.assertTrue(all(r.headers["x-aurora-workload-class"] == "compute" for r in calcs))
            self.assertLess(took, 2.0)
            self.back.release.set(); done = await asyncio.gather(*chats)
            self.assertTrue(all(r.status_code == 200 for r in done))
        self.assertEqual(self.g.SCHEDS["inference"].hwm, 1)                                # inference never exceeded its limit
        self.assertEqual(self.g.SCHEDS["inference"].active, 0); self.assertEqual(self.g.SCHEDS["compute"].active, 0)

    async def test_compute_saturation_is_bounded_and_does_not_touch_inference(self):
        sc = self.g.SCHEDS["compute"]; sc.cfg.update(max_active=1, max_queue=2, max_queue_per=2, queue_wait=1)
        gate = asyncio.Event(); inner = self.back

        async def slow_compute(scope, receive, send):           # make compute hold its slot so the queue fills
            if scope["path"].startswith("/v1/compute/"): await gate.wait()
            return await inner(scope, receive, send)
        self.app = self.g.Guardian(slow_compute)
        async with client(self.app) as c:
            held = [asyncio.create_task(c.post("/v1/compute/concrete-volume", json={"a": 1, "i": i}, timeout=30)) for i in range(3)]
            for _ in range(100):
                if sc.active == 1 and sc.waiting() == 2: break
                await asyncio.sleep(0.01)
            r = await c.post("/v1/compute/concrete-volume", json={"a": 1})
            self.assertEqual(r.status_code, 503); self.assertEqual(r.json()["error"]["code"], "GUARDIAN_BUSY")
            self.assertEqual(self.g.SCHEDS["inference"].active, 0)                         # the other class is untouched
            gate.set(); res = await asyncio.gather(*held)
            self.assertTrue(all(x.status_code == 200 for x in res))
        self.assertEqual(sc.active, 0); self.assertEqual(sc.waiting(), 0)

    async def test_queued_compute_times_out_explicitly(self):
        sc = self.g.SCHEDS["compute"]; sc.cfg.update(max_active=1, queue_wait=1)
        gate = asyncio.Event(); inner = self.back

        async def slow_compute(scope, receive, send):
            if scope["path"].startswith("/v1/compute/"): await gate.wait()
            return await inner(scope, receive, send)
        async with client(self.g.Guardian(slow_compute)) as c:
            first = asyncio.create_task(c.post("/v1/compute/concrete-volume", json={"a": 1}, timeout=30))
            await asyncio.sleep(0.05)
            t = time.monotonic(); r = await c.post("/v1/compute/concrete-volume", json={"a": 2}, timeout=30)
            self.assertEqual(r.status_code, 503); self.assertLess(time.monotonic() - t, 3)     # bounded wait, never pending forever
            gate.set(); self.assertEqual((await first).status_code, 200)
        self.assertEqual(sc.active, 0)

    async def test_compute_processing_deadline_is_its_own(self):
        sc = self.g.SCHEDS["compute"]; sc.cfg.update(max_processing=1)

        async def hang(scope, receive, send): await asyncio.sleep(30)
        async with client(self.g.Guardian(hang)) as c:
            t = time.monotonic(); r = await c.post("/v1/compute/concrete-volume", json={"a": 1}, timeout=30)
        self.assertEqual(r.status_code, 504); self.assertLess(time.monotonic() - t, 5)
        self.assertEqual(sc.active, 0)
        self.assertEqual(self.g.SCHEDS["inference"].cfg["max_processing"], self.g.MAX_PROCESSING)   # inference deadline unchanged

    async def test_envelope_limits_still_apply_to_compute(self):
        async with client(self.app) as c:
            r = await c.post("/v1/compute/concrete-volume", content=b"x" * (self.g.MAX_BODY + 1), headers={"content-type": "application/json"})
        self.assertEqual(r.status_code, 413)

    async def test_status_keeps_legacy_keys_and_adds_classes(self):
        from fastapi import FastAPI
        api = FastAPI(); api.include_router(self.g.routes(lambda req: None))
        async with client(self.g.Guardian(api)) as c:
            s = (await c.get("/v1/guardian/status")).json()
        for k in ("version", "active", "max_active", "counters", "scheduler", "max_processing_seconds", "cancel_on_disconnect"):
            self.assertIn(k, s)
        self.assertEqual(s["max_active"], self.g.MAX_ACTIVE)
        self.assertEqual(set(s["classes"]), {"inference", "compute"})
        self.assertEqual(s["classes"]["inference"]["max_active"], self.g.MAX_ACTIVE)
        self.assertEqual(s["routes_by_class"]["compute"], ["POST /v1/compute/concrete-volume"])
        self.assertEqual(s["compute_resources"]["backends"][0]["id"], "local-ollama"); self.assertFalse(s["compute_resources"]["vram_pooling"])

    async def test_lease_cannot_be_taken_from_compute(self):
        from fastapi import FastAPI
        api = FastAPI(); api.include_router(self.g.routes(lambda req: None))
        self.g.ROUTE_CLASS[("POST", "/v1/scheduler/lease")] = "compute"            # misconfiguration on purpose
        try:
            async with client(self.g.Guardian(api)) as c:
                r = await c.post("/v1/scheduler/lease", json={"max_seconds": 5})
            self.assertNotEqual(r.status_code, 200)
            self.assertEqual(self.g.SCHED.leases, {})
        finally:
            self.g.ROUTE_CLASS.pop(("POST", "/v1/scheduler/lease"), None)


class GatewayLanes(unittest.IsolatedAsyncioTestCase):
    async def test_calc_lane_is_independent_of_heavy(self):
        import lane, config
        heavy = lane.Lane(2, 1, 5, "heavy"); calc = lane.Lane(config.CALC_INFLIGHT, config.CALC_QUEUE, config.CALC_WAIT, "calc")
        hold = asyncio.Event()

        async def occupy(l):
            async with l.slot(): await hold.wait()
        hs = [asyncio.create_task(occupy(heavy)) for _ in range(3)]
        await asyncio.sleep(0.05)
        self.assertEqual((heavy.active, heavy.waiting), (2, 1))
        with self.assertRaises(Exception) as cm:
            async with heavy.slot(): pass
        self.assertEqual(cm.exception.headers.get("X-Aurora-Busy-Layer"), "gateway-lane:heavy")
        t = time.monotonic()
        async with calc.slot(): pass
        self.assertLess(time.monotonic() - t, 0.5)
        hold.set(); await asyncio.gather(*hs)

    def test_gateway_calc_capacity_fits_inside_core_compute_class(self):
        import config
        g = fresh_guardian(); core = g.CLASS_LIMITS["compute"]
        self.assertLessEqual(config.CALC_INFLIGHT + config.CALC_QUEUE, core["max_active"] + core["max_queue"])
        self.assertLessEqual(config.CALC_INFLIGHT + config.CALC_QUEUE, core["max_readers"])

    def test_calc_routes_use_the_calc_lane(self):
        src = (Path(__file__).resolve().parents[1] / "app.py").read_text(encoding="utf-8")
        orch = (Path(__file__).resolve().parents[1] / "orchestrator.py").read_text(encoding="utf-8")
        for text in (src, orch):
            i = text.index('"/v1/compute/concrete-volume"'); window = text[max(0, i - 200):i]
            self.assertIn("lane.calc.slot()", window); self.assertNotIn("lane.heavy.slot()", window)


class TaskBudgets(unittest.IsolatedAsyncioTestCase):
    async def test_slow_model_tasks_do_not_use_up_calculation_slots(self):
        import tasks
        from errors import ApiError
        hold = asyncio.Event()
        async def slow(pr): await hold.wait(); return {}
        async def calc(pr): return {"ok": True}
        owner = "owner-tb"
        for _ in range(4): tasks.create(owner, "chat", slow)
        with self.assertRaises(ApiError) as cm: tasks.create(owner, "chat", slow)
        self.assertEqual(cm.exception.status, 429)                               # the model budget is still bounded
        t = tasks.create(owner, "calculation", calc)                              # but a calculation is still accepted
        for _ in range(50):
            if t["status"] == "completed": break
            await asyncio.sleep(0.01)
        self.assertEqual(t["status"], "completed")
        for _ in range(4): tasks.create(owner, "calculation", slow)
        with self.assertRaises(ApiError): tasks.create(owner, "calculation", slow)   # and calculations have their own bound
        hold.set(); await asyncio.sleep(0.05)


class Readiness(unittest.IsolatedAsyncioTestCase):
    async def test_model_server_down_does_not_read_as_calculations_down(self):
        import app as gw, core_client
        from unittest import mock
        async def no_health(): return None
        async def alive(): return True
        with mock.patch.object(core_client, "core_health", no_health), mock.patch.object(core_client, "core_live", alive):
            r = await gw.ready(None)
        body = json.loads(r.body)
        self.assertEqual(r.status_code, 503); self.assertEqual(body["status"], "not_ready"); self.assertFalse(body["core"])   # contract unchanged
        self.assertEqual(body["capabilities"], {"calculations": True, "inference": False})

    async def test_core_down_reads_as_everything_down(self):
        import app as gw, core_client
        from unittest import mock
        async def none(): return None
        async def dead(): return False
        with mock.patch.object(core_client, "core_health", none), mock.patch.object(core_client, "core_live", dead):
            body = json.loads((await gw.ready(None)).body)
        self.assertEqual(body["capabilities"], {"calculations": False, "inference": False})


if __name__ == "__main__":
    unittest.main()
