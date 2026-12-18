"""LABEL: real core code (server.main:app) + SIMULATED Ollama. Not a real-model test."""
import os
import json, sys, time, threading, httpx
K = open("/tmp/aua_key").read().strip(); G = "http://127.0.0.1:8001"; C = "http://127.0.0.1:8000"
H = {"Authorization": "Bearer " + K}; CH = {"Authorization": "Bearer testcorekey"}
res = []
def t(name, ok, info=""): res.append((name, bool(ok), info)); print(("PASS " if ok else "FAIL ") + name, info)
def post(p, b, h=H, **k): return httpx.post(G + p, json=b, headers=h, timeout=90, **k)
m = {"model": "aurora-fast", "messages": [{"role": "user", "content": "ola"}]}
# parity: concrete volume gateway vs core direct
a = post("/v1/calculations", {"operation": "concrete_volume", "inputs": {"area_m2": 240, "thickness_cm": 18, "extra_percent": 7}}).json()["result"]
b = httpx.post(C + "/v1/compute/concrete-volume", json={"area_m2": 240, "thickness_cm": 18, "extra_percent": 7}, headers=CH).json()
t("parity calc gateway==core", a == b, a["total_volume_m3"])
# parity chat content gateway vs core
g = post("/v1/chat/completions", m).json()["choices"][0]["message"]["content"]
c = httpx.post(C + "/v1/chat/completions", json=m, headers=CH).json()["choices"][0]["message"]["content"]
t("parity chat content", g == c, g)
# counters increase via gateway
s0 = httpx.get(C + "/v1/guardian/status", headers=CH).json()["counters"]["completed"]; post("/v1/chat/completions", m)
s1 = httpx.get(C + "/v1/guardian/status", headers=CH).json()["counters"]["completed"]; t("guardian counts gateway call", s1 == s0 + 1)
# auth
t("401 no key", httpx.get(G + "/v1/models").status_code == 401)
t("401 bad key", httpx.get(G + "/v1/models", headers={"Authorization": "Bearer cpk_x"}).status_code == 401)
t("x-api-key ok", httpx.get(G + "/v1/models", headers={"x-api-key": K}).status_code == 200)
e = httpx.get(G + "/v1/models", headers={"x-api-key": "bad"}); t("401 not 402/quota", e.status_code == 401 and "quota" not in e.text.lower())
for p in ("/v1/system", "/v1/engines", "/v1/core/ask", "/v1/guardian/status", "/v1/phoenix/status", "/docs", "/openapi.json", "/../etc/passwd"):
    t("blocked " + p, httpx.get(G + p, headers=H).status_code == 404)
# honest unsupported
r = post("/v1/chat/completions", {**m, "stream": True}); t("buffered SSE chat", r.status_code == 200 and "text/event-stream" in r.headers.get("content-type", "") and r.text.endswith("data: [DONE]\n\n"))
r = post("/v1/chat/completions", {"model": "aurora-fast", "messages": [{"role": "user", "content": [{"type": "image_url", "image_url": {"url": "x"}}]}]}); t("image part -> 400", r.status_code == 400)
r = post("/v1/chat/completions", {**m, "response_format": {"type": "json_schema", "json_schema": {"name": "x", "schema": {}, "strict": True}}}); t("strict schema -> 400", r.status_code == 400)
r = post("/v1/chat/completions", {**m, "model": "gpt-4o"}); t("unknown model 404", r.status_code == 404)
r = post("/v1/messages", {"model": "aurora-fast", "max_tokens": 10, "thinking": {"type": "enabled", "budget_tokens": 100}, "messages": [{"role": "user", "content": "x"}]}, {"x-api-key": K}); t("anthropic thinking 400 + shape", r.status_code == 400 and r.json()["type"] == "error" and "thinking" in r.text)
r = post("/v1/chat/completions", {**m, "tools": [{"type": "web_search"}]}); t("web_search tool 400", r.status_code == 400)
r = httpx.post(G + "/v1/chat/completions", content=b"x" * 2_000_000, headers=H); t("413 body", r.status_code == 413)
r = post("/v1/messages", {"model": "aurora-fast", "max_tokens": 5, "messages": [{"role": "user", "content": "ola"}]}, {"x-api-key": K}); t("anthropic shape ok", r.json().get("type") == "message")
# function tool passthrough translation
r = post("/v1/responses", {"model": "aurora-fast", "input": [{"type": "message", "role": "user", "content": "x"}, {"type": "function_call", "call_id": "c1", "name": "f", "arguments": "{}"}, {"type": "function_call_output", "call_id": "c1", "output": "42"}], "tools": [{"type": "function", "name": "f", "parameters": {"type": "object", "properties": {}}}]}); t("responses with tool history", r.status_code == 200)
# capabilities honesty
cap = httpx.get(G + "/v1/capabilities", headers=H).json()["capabilities"]; st = {c["id"]: c["state"] for c in cap}
t("no capability AVAILABLE without ledger", "AVAILABLE" not in st.values()); t("agents unavailable", st["agents"] == "UNAVAILABLE" and st["audio"] == "UNAVAILABLE")
# tasks + isolation + cancel
r = post("/v1/tasks", {"type": "calculation", "input": {"operation": "concrete_volume", "inputs": {"area_m2": 10, "thickness_cm": 10}}}); tid = r.json()["id"]; time.sleep(1.5)
t("task completes", r.status_code == 202 and httpx.get(G + "/v1/tasks/" + tid, headers=H).json()["status"] == "completed")
import subprocess
K2 = subprocess.check_output(["python3", "-c", "import keystore;print(keystore.create('o')[0])"], env={"AUA_DATA": "/tmp/aua_d", "AUA_LOGS": "/tmp/aua_l", "PATH": "/usr/bin:/bin"}, cwd=os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))).decode().strip()
t("task isolation 404", httpx.get(G + "/v1/tasks/" + tid, headers={"Authorization": "Bearer " + K2}).status_code == 404)
t("scope: key without files/doc has no extra", httpx.post(G + "/v1/calculations", json={"operation": "x"}, headers={"Authorization": "Bearer " + K2}).status_code == 400)
# contention: personal request directly on core while gateway job runs
out = {}
def slow(): out["g"] = post("/v1/chat/completions", {"model": "aurora-fast", "messages": [{"role": "user", "content": "SLOWFOREVER"}]}, timeout=None) if False else None
def gw_slow():
    try: out["g"] = httpx.post(G + "/v1/chat/completions", json={"model": "aurora-fast", "messages": [{"role": "user", "content": "slow please"}]}, headers=H, timeout=90).status_code
    except Exception as ex: out["g"] = str(ex)
th = threading.Thread(target=gw_slow); th.start(); time.sleep(0.3)
pr = httpx.post(C + "/v1/chat/completions", json=m, headers=CH, timeout=30)
th.join(); t("personal direct call during gateway job returns 200 or GUARDIAN_BUSY (never hangs)", pr.status_code in (200, 503), str(pr.status_code))
# overload: queue
def bg(i): out["o%d" % i] = httpx.post(G + "/v1/chat/completions", json=m, headers=H, timeout=90).status_code
ths = [threading.Thread(target=bg, args=(i,)) for i in range(6)]; [x.start() for x in ths]; [x.join() for x in ths]
codes = sorted(out["o%d" % i] for i in range(6)); t("burst: only 200/429/503 (per-key concurrency cap, queue, overload)", set(codes) <= {200, 429, 503}, str(codes))
print(sum(1 for r in res if r[1]), "/", len(res), "passed")
sys.exit(0 if all(r[1] for r in res) else 1)
