"""Stress and isolation check of the gateway per-key concurrency cap (Guard, aurora_unified/app.py). In-process ASGI, no
sockets, no core, no model. Runs against whatever app.py is in this tree, so it can measure a tree before and after a change.
  python conc_cap_stress.py [rounds=20]
Each round, with fresh keys:
  1. burst: 200 concurrent POSTs with slow bodies for key A (max_conc=3) while the inner app is held -> exactly 3 may enter;
  2. isolation: key B (max_conc=2) sends 2 requests during A's burst -> both enter (A's saturation does not affect B);
  3. authentication: 50 concurrent requests with an invalid key -> 401, or 429 once the auth failure limiter blocks the
     client (intended), never 200; nothing enters, no slot used;
  4. light requests (GET) are not counted against the cap;
  5. clients that time out / disconnect mid-body and bodies over the limit never hold a slot;
  6. release -> every request answers (no deadlock, 10 s bound); _inflight back to 0 for every key (no leak);
  7. after the burst, sequential requests pass again.
Then latency: 2000 sequential and 2000 concurrent (in groups of 50, max_conc high) requests through Guard to an instant app.
Exit 1 if any invariant fails."""
import asyncio, json, os, statistics, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "aurora_unified")); sys.path.insert(0, str(ROOT / "aurora_unified" / "tests"))
import p2_env  # noqa: F401,E402  (isolated AUA_DATA; must precede gateway imports)
import httpx, keystore  # noqa: E402
import app as appmod  # noqa: E402

CHAT = "/v1/chat/completions"
MSG = {"model": "aurora-fast", "messages": [{"role": "user", "content": "x"}]}


def held_app(inside, release):
    async def app(scope, receive, send):
        if scope["type"] != "http": return
        if scope["method"] == "POST": inside.append(scope["aua"]["key"]["id"])   # light GETs are not counted here
        await release.wait()
        await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json")]})
        await send({"type": "http.response.body", "body": b"{}"})
    return app


async def instant(scope, receive, send):
    if scope["type"] != "http": return
    await send({"type": "http.response.start", "status": 200, "headers": [(b"content-type", b"application/json")]})
    await send({"type": "http.response.body", "body": b"{}"})


async def slow_body(delay=0.2):
    yield b'{"model": "aurora-fast", '
    await asyncio.sleep(delay)
    yield b'"messages": [{"role": "user", "content": "x"}]}'


async def one_round(r):
    fails = []
    ka, _ = keystore.create("stress-a-%d" % r, scopes=["chat"], rate_chat=10**6, max_conc=3)
    kb, _ = keystore.create("stress-b-%d" % r, scopes=["chat"], rate_chat=10**6, max_conc=2)
    ida, idb = keystore.verify(ka)["id"], keystore.verify(kb)["id"]
    inside, release = [], asyncio.Event()
    guard = appmod.Guard(held_app(inside, release))
    tr = httpx.ASGITransport(app=guard, client=("127.0.0.1", 1))
    async with httpx.AsyncClient(transport=tr, base_url="http://gw", timeout=30) as c:
        ha = {"Authorization": "Bearer " + ka, "content-type": "application/json"}
        hb = {"Authorization": "Bearer " + kb, "content-type": "application/json"}
        a = [asyncio.create_task(c.post(CHAT, content=slow_body(), headers=ha)) for _ in range(200)]
        b = [asyncio.create_task(c.post(CHAT, content=slow_body(), headers=hb)) for _ in range(2)]
        bad = [asyncio.create_task(c.post(CHAT, json=MSG, headers={"Authorization": "Bearer chavedatuaaurora_invalid%d" % i})) for i in range(50)]
        light = [asyncio.create_task(c.get("/v1/models", headers=ha)) for _ in range(5)]
        for _ in range(250):                                  # until every request is inside or answered
            await asyncio.sleep(0.02)
            if inside.count(ida) + sum(x.done() for x in a) >= 200 and inside.count(idb) + sum(x.done() for x in b) >= 2: break
        ea, eb = inside.count(ida), inside.count(idb)
        if ea != 3: fails.append("burst: %d requests of key A entered, cap is 3" % ea)
        if eb != 2: fails.append("isolation: key B entered %d/2 while A was saturated" % eb)
        if appmod._inflight[ida] != 3: fails.append("inflight A while held = %d" % appmod._inflight[ida])
        early = [x.result().status_code for x in a if x.done()]
        if sorted(set(early)) != [429]: fails.append("rejected A requests not all 429: %s" % sorted(set(early)))
        # 5: with a fresh key C (max_conc=1): a client whose body never completes, then an oversized body
        kc, _ = keystore.create("stress-c-%d" % r, scopes=["chat"], rate_chat=10**6, max_conc=1); idc = keystore.verify(kc)["id"]
        hc = {"Authorization": "Bearer " + kc, "content-type": "application/json"}

        async def never_ends():
            yield b'{"model": '
            await asyncio.sleep(60)
        stuck = asyncio.create_task(c.post(CHAT, content=never_ends(), headers=hc))
        await asyncio.sleep(0.3)
        if appmod._inflight[idc] != 0: fails.append("a request still uploading its body holds a slot (%d)" % appmod._inflight[idc])
        stuck.cancel()
        big = await c.post(CHAT, content=b"x" * 1_900_000, headers=hc)
        if big.status_code != 413 or appmod._inflight[idc] != 0: fails.append("oversized body: %s, inflight %d" % (big.status_code, appmod._inflight[idc]))
        t0 = time.monotonic(); release.set()
        try:
            res = await asyncio.wait_for(asyncio.gather(*a, *b, *bad, *light), 10)
        except asyncio.TimeoutError:
            fails.append("DEADLOCK: requests still pending 10 s after release"); res = []
        if res:
            ca = [x.status_code for x in res[:200]]; cb = [x.status_code for x in res[200:202]]
            cbad = [x.status_code for x in res[202:252]]; cl = [x.status_code for x in res[252:]]
            if sorted(ca).count(200) != 3 or sorted(ca).count(429) != 197: fails.append("key A codes: %d x200, %d x429" % (ca.count(200), ca.count(429)))
            if cb != [200, 200]: fails.append("key B codes %s" % cb)
            if set(cbad) != {401, 429}.intersection(set(cbad)) or 200 in cbad: fails.append("invalid key codes %s" % sorted(set(cbad)))
            if any(x == 429 for x in cl): fails.append("light GET counted against the cap: %s" % cl)
        for k, i in (("A", ida), ("B", idb), ("C", idc)):
            if appmod._inflight[i] != 0: fails.append("LEAK: inflight %s = %d after all requests" % (k, appmod._inflight[i]))
        # 7: the cap is usable again
        inside.clear()
        g2 = appmod.Guard(instant); t2 = httpx.ASGITransport(app=g2, client=("127.0.0.1", 1))
        async with httpx.AsyncClient(transport=t2, base_url="http://gw", timeout=10) as c2:
            again = [(await c2.post(CHAT, json=MSG, headers=ha)).status_code for _ in range(5)]
        if again != [200] * 5: fails.append("after burst, sequential requests: %s" % again)
    return fails, time.monotonic() - t0


async def latency(n=2000, group=50):
    k, _ = keystore.create("stress-lat", scopes=["chat"], rate_chat=10**7, max_conc=10**6)
    g = appmod.Guard(instant); tr = httpx.ASGITransport(app=g, client=("127.0.0.1", 1))
    h = {"Authorization": "Bearer " + k}
    async with httpx.AsyncClient(transport=tr, base_url="http://gw", timeout=30) as c:
        seq = []
        for _ in range(n):
            t = time.perf_counter(); r = await c.post(CHAT, json=MSG, headers=h); seq.append(time.perf_counter() - t)
            assert r.status_code == 200, r.status_code
        t = time.perf_counter()
        for _ in range(n // group):
            rs = await asyncio.gather(*[c.post(CHAT, json=MSG, headers=h) for _ in range(group)])
            assert all(x.status_code == 200 for x in rs)
        conc = time.perf_counter() - t
    return {"sequential_median_ms": round(statistics.median(seq) * 1000, 3), "sequential_p95_ms": round(sorted(seq)[int(n * .95)] * 1000, 3),
            "concurrent_total_s": round(conc, 3), "concurrent_req_per_s": round(n / conc, 1)}


def main():
    rounds = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    allf = []; rel = []
    for r in range(rounds):
        f, dt = asyncio.run(one_round(r)); allf += ["round %d: %s" % (r, x) for x in f]; rel.append(dt)
    lat = asyncio.run(latency())
    out = {"tree_app_py": str(ROOT / "aurora_unified" / "app.py"), "rounds": rounds, "failures": allf,
           "max_seconds_from_release_to_all_answered": round(max(rel), 3), "latency": lat}
    print(json.dumps(out, indent=1))
    return 1 if allf else 0


if __name__ == "__main__":
    sys.exit(main())
