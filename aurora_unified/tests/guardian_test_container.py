"""LABEL: real core code + SIMULATED Ollama (STUB_DELAY=2)."""
import os
import asyncio, httpx, time, sys
sys.path.insert(0, os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..")))
C = "http://127.0.0.1:8000"; H = {"Authorization": "Bearer testcorekey"}
res = []
def t(n, ok, i=""): res.append(ok); print(("PASS " if ok else "FAIL ") + n, i)
def st(): return httpx.get(C + "/v1/guardian/status", headers=H).json()
M = lambda c="x": {"model": "aurora-fast", "messages": [{"role": "user", "content": c}]}
async def req(c, principal, content="x", timeout=60):
    t0 = time.monotonic()
    try:
        r = await c.post(C + "/v1/chat/completions", json=M(content), headers={**H, "X-Aurora-Principal": principal}, timeout=timeout)
        return principal, r.status_code, time.monotonic() - t0
    except httpx.TimeoutException:
        return principal, "client-timeout", time.monotonic() - t0
async def main():
    # 2. disconnect frees the slot
    async with httpx.AsyncClient() as c:
        r = await req(c, "gw:1", "SLOWFOREVER", timeout=1.5)
    await asyncio.sleep(1.5); s = st()
    t("disconnect frees Guardian slot (was: stuck 60 s)", s["active"] == 0 and s["counters"]["cancelled"] >= 1, str((s["active"], s["counters"]["cancelled"])))
    async with httpx.AsyncClient() as c:
        t("next request OK right after cancel", (await req(c, "personal"))[1] == 200)
    # 3. fairness: gw floods, personal arrives later but must not wait behind all of gw
    async with httpx.AsyncClient() as c:
        tasks = [asyncio.create_task(req(c, "gw:1")) for _ in range(4)]; await asyncio.sleep(0.3)
        tasks.append(asyncio.create_task(req(c, "gw:1"))); await asyncio.sleep(0.1)   # 1 running + 3 queued? (limit 3 per principal)
        tasks.append(asyncio.create_task(req(c, "personal"))); out = await asyncio.gather(*tasks)
    codes = [(p, s) for p, s, _ in out]; print(codes)
    order = sorted(out, key=lambda x: x[2]); done_ok = [p for p, s, _ in order if s == 200]
    t("per-principal queue limit -> 503 GUARDIAN_BUSY for excess", any(s == 503 for p, s, _ in out) , str(codes))
    t("personal served before the last gateway request (fair)", done_ok.index("personal") < len(done_ok) - 1, str(done_ok))
    # 4. lease: holds the slot, others wait, release frees
    async with httpx.AsyncClient() as c:
        l = (await c.post(C + "/v1/scheduler/lease", json={"max_seconds": 30}, headers={**H, "X-Aurora-Principal": "gw:w"})).json()
        s = st(); t("lease holds slot", s["active"] == 1 and s["scheduler"]["leases"] == 1, str(s["active"]))
        w = asyncio.create_task(req(c, "personal")); await asyncio.sleep(1)
        t("request waits while lease held", not w.done() and st()["scheduler"]["waiting"].get("personal") == 1)
        d = (await c.delete(C + "/v1/scheduler/lease/" + l["lease_id"], headers=H)).json(); r = await w
        t("release -> queued request proceeds", d["released"] and r[1] == 200, str(r))
        t("double release is a no-op", (await c.delete(C + "/v1/scheduler/lease/" + l["lease_id"], headers=H)).json()["released"] is False)
        l2 = (await c.post(C + "/v1/scheduler/lease", json={"max_seconds": 1}, headers=H)).json(); await asyncio.sleep(2.3)
        t("lease expires automatically", st()["active"] == 0 and st()["scheduler"]["leases"] == 0)
    # 5. queue wait timeout / cancel while queued
    async with httpx.AsyncClient() as c:
        a = asyncio.create_task(req(c, "gw:1")); await asyncio.sleep(0.3)
        b = asyncio.create_task(req(c, "gw:2", timeout=0.8)); r = await b; await a; await asyncio.sleep(0.3)
        s = st(); t("client leaving while queued removes it", r[1] == "client-timeout" and s["scheduler"]["waiting"] == {} and s["active"] == 0, str(s["scheduler"]))
    # core/ask in-process
    r = httpx.post(C + "/v1/core/ask", json={"question": "volume de betao?"}, headers=H, timeout=30); t("/v1/core/ask 200 (no self-call)", r.status_code == 200)
    # 6. auth still enforced inside guardian
    t("401 still 401", httpx.post(C + "/v1/chat/completions", json=M()).status_code == 401)
    # 7. unit: aging beats virtual time
    import importlib, server.v888_guardian as g
    sc = g.Scheduler(); now = time.monotonic(); loop = asyncio.get_running_loop()
    sc.queues = {"a": __import__("collections").deque([(loop.create_future(), now)]), "b": __import__("collections").deque([(loop.create_future(), now - 25)])}
    sc.vt = {"a": 0.0, "b": 99.0}; t("aging: starved old waiter (high vt) served first", sc._pick() == "b")
    sc.queues["b"][0] = (sc.queues["b"][0][0], now); t("no aging: lowest virtual time first", sc._pick() == "a")
    print(sum(res), "/", len(res))
asyncio.run(main())
