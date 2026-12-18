"""Real-machine tests: real gateway + real Ollama + real Aurora on :8000. Writes results\real_test_results.md (no secrets)."""
import asyncio, json, os, sys, time, socket
from pathlib import Path
import httpx, psutil
import keystore

ROOT = Path(__file__).resolve().parent
AURORA = ROOT.parent
B = "http://127.0.0.1:8001"
R = []
created = []

def rec(name, status, detail=""):
    R.append({"test": name, "status": status, "detail": detail}); print(f"{status:7} {name} {detail}")
def chk(name, ok, detail=""): rec(name, "PASS" if ok else "FAIL", detail)
def H(k): return {"Authorization": "Bearer " + k}
def fresh():
    k, i = keystore.create("test-throwaway"); created.append(i); return k, i
def up(host, port):
    try:
        with socket.create_connection((host, port), timeout=2): return True
    except OSError: return False
CH = {"model": "aurora-fast", "messages": [{"role": "user", "content": "Diz apenas: ola"}], "max_tokens": 32, "temperature": 0}

async def main():
    chk("gateway reachable on 127.0.0.1:8001", up("127.0.0.1", 8001))
    try:
        ls = [c for c in psutil.net_connections(kind="inet") if c.status == "LISTEN" and c.laddr.port == 8001]
        chk("listener bound ONLY to 127.0.0.1:8001", bool(ls) and all(c.laddr.ip == "127.0.0.1" for c in ls), str([c.laddr.ip for c in ls]))
    except Exception as e:
        rec("listener bound only to loopback", "SKIPPED", type(e).__name__)
    async with httpx.AsyncClient(timeout=200, trust_env=False) as c:
        try:
            tags = {m["name"] for m in (await c.get("http://127.0.0.1:11434/api/tags")).json()["models"]}
            chk("Ollama has both real model tags", {"granite3.3:2b", "qwen3:4b-instruct-2507-q4_K_M"} <= tags)
        except Exception as e: rec("Ollama tags", "FAIL", type(e).__name__)
        sq = AURORA / "knowledge" / "registry" / "core_lab.sqlite3"
        before = (sq.stat().st_mtime_ns, sq.stat().st_size) if sq.exists() else None
        key, kid = fresh()
        for p, m in (("/health", "GET"), ("/v1/models", "GET"), ("/v1/chat/completions", "POST"), ("/v1/system", "GET")):
            chk(f"no key {m} {p} -> 401", (await c.request(m, B + p)).status_code == 401)
        chk("invalid key -> 401", (await c.get(B + "/v1/models", headers=H("cpk_invalid"))).status_code == 401)
        chk("health with key", (await c.get(B + "/health", headers=H(key))).status_code == 200)
        r = await c.get(B + "/v1/models", headers=H(key))
        chk("models = aurora-fast, aurora-pro only", [m["id"] for m in r.json()["data"]] == ["aurora-fast", "aurora-pro"])
        for mdl in ("aurora-fast", "aurora-pro"):
            k, _ = fresh(); t = time.monotonic()
            r = await c.post(B + "/v1/chat/completions", headers=H(k), json={**CH, "model": mdl})
            ok = r.status_code == 200 and bool(r.json()["choices"][0]["message"]["content"].strip())
            chk(f"real generation {mdl}", ok, f"{r.status_code} {time.monotonic()-t:.1f}s")
        for p in ("/v1/system", "/v1/engines", "/v1/stats", "/v1/core/notes", "/v1/core/status", "/v1/guardian/status", "/v1/learning/packages", "/docs", "/openapi.json", "/", "/assets/x", "/api/tags"):
            k, _ = fresh(); chk(f"admin path {p} with valid key -> 404", (await c.get(B + p, headers=H(k))).status_code == 404)
        if up("127.0.0.1", 8000):
            chk("ConstruPilot key rejected by Aurora :8000 (/v1/system)", (await c.get("http://127.0.0.1:8000/v1/system", headers=H(key))).status_code == 401)
            chk("ConstruPilot key rejected by Aurora :8000 (/v1/core/notes)", (await c.get("http://127.0.0.1:8000/v1/core/notes", headers=H(key))).status_code == 401)
        else: rec("Aurora :8000 rejects ConstruPilot key", "SKIPPED", "Aurora not running on 8000")
        bad = {"tools": {**CH, "tools": [{"type": "function"}]}, "tool role": {**CH, "messages": [{"role": "tool", "content": "x"}]},
               "image": {**CH, "messages": [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": "http://x"}}]}]},
               "stream": {**CH, "stream": True}, "raw tag": {**CH, "model": "granite3.3:2b"}, "internal model": {**CH, "model": "bge-m3"}}
        for n, b in bad.items():
            k, _ = fresh(); r = await c.post(B + "/v1/chat/completions", headers=H(k), json=b); chk(f"reject {n}", r.status_code in (400, 404), str(r.status_code))
        k, _ = fresh(); chk("invalid JSON -> 400", (await c.post(B + "/v1/chat/completions", headers=H(k), content=b"{x")).status_code == 400)
        k, _ = fresh(); chk("oversize body -> 413", (await c.post(B + "/v1/chat/completions", headers=H(k), content=b"x" * 300000)).status_code == 413)
        # isolation
        k, _ = fresh()
        await c.post(B + "/v1/chat/completions", headers=H(k), json={**CH, "messages": [{"role": "user", "content": "A palavra secreta e ZEBRA-7731. Guarda-a."}]})
        r = await c.post(B + "/v1/chat/completions", headers=H(k), json={**CH, "max_tokens": 64, "messages": [{"role": "user", "content": "Qual era a palavra secreta que te disse antes?"}]})
        chk("sessions isolated: no memory of previous request", "ZEBRA-7731" not in r.text)
        after = (sq.stat().st_mtime_ns, sq.stat().st_size) if sq.exists() else None
        rec("Aurora private DB untouched (core_lab.sqlite3)", "SKIPPED" if before is None else ("PASS" if before == after else "FAIL"), "file absent" if before is None else "")
        # rate limit
        k, _ = fresh(); codes = []
        for _ in range(11): codes.append((await c.post(B + "/v1/chat/completions", headers=H(k), json={"model": "aurora-fast"})).status_code)
        chk("rate limit 10/min: 11th -> 429", codes[:10] == [400] * 10 and codes[10] == 429, str(codes))
        # queue overflow with real generation
        k, _ = fresh()
        big = {"model": "aurora-pro", "max_tokens": 300, "messages": [{"role": "user", "content": "Escreve um texto longo sobre betao armado."}]}
        rs = await asyncio.gather(*[c.post(B + "/v1/chat/completions", headers=H(k), json=big) for _ in range(6)], return_exceptions=True)
        codes = sorted(r.status_code if hasattr(r, "status_code") else -1 for r in rs)
        busy = [r for r in rs if hasattr(r, "status_code") and r.status_code == 503]
        chk("bounded queue: >=3 of 6 concurrent rejected 503 w/ Retry-After; >=1 served", codes.count(503) >= 3 and 200 in codes and all(r.headers.get("retry-after") for r in busy), str(codes))
        # revoke / rotate
        k, i = fresh(); a = (await c.get(B + "/v1/models", headers=H(k))).status_code
        keystore.revoke(i); chk("revoked key rejected immediately", a == 200 and (await c.get(B + "/v1/models", headers=H(k))).status_code == 401)
    # log hygiene
    lg = (ROOT / "logs" / "gateway.log").read_text(encoding="utf-8", errors="ignore")
    chk("gateway.log: no keys, prompts or auth headers", not any(x in lg for x in ("cpk_", "ZEBRA", "Bearer", "betao armado", "Diz apenas")))
    chk("keys.json stores hashes only", "cpk_" not in (ROOT / "data" / "keys.json").read_text(encoding="utf-8"))

try:
    asyncio.run(main())
finally:
    for i in created: keystore.revoke(i)
    out = ROOT / "results"; out.mkdir(exist_ok=True)
    (out / "real_test_results.json").write_text(json.dumps(R, indent=2), encoding="utf-8")
    p = sum(r["status"] == "PASS" for r in R); f = sum(r["status"] == "FAIL" for r in R); s = sum(r["status"] == "SKIPPED" for r in R)
    md = [f"# Real-machine test results\n", f"PASS {p} / FAIL {f} / SKIPPED {s}\n", "| status | test | detail |", "|---|---|---|"] + [f"| {r['status']} | {r['test']} | {r['detail']} |" for r in R]
    (out / "real_test_results.md").write_text("\n".join(md), encoding="utf-8")
    print(f"\nPASS {p} FAIL {f} SKIPPED {s}")
sys.exit(1 if f else 0)
