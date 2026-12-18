"""LABELS: engines rc_pdf/rc_ocr/rc_table/rc577/rc59 = REAL (container); LLM + vision model = SIMULATED (stub2); core = REAL code."""
import asyncio, base64, json, sys, time, threading, httpx
import os
FX = os.environ.get("AUA_P2_FX", "/home/claude/p2/fx").rstrip("/") + "/"; G = "http://127.0.0.1:8001"; C = "http://127.0.0.1:8000"
K = open(os.environ.get("AUA_KEY_FULL", "/tmp/aua_keyfull")).read(); KB = open(os.environ.get("AUA_KEY_BASIC", "/tmp/aua_keybasic")).read()
H = {"Authorization": "Bearer " + K}; HB = {"Authorization": "Bearer " + KB}; CH = {"Authorization": "Bearer testcorekey"}
res = []
def t(n, ok, i=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, str(i)[:170])
P = lambda p, b, h=H, **k: httpx.post(G + p, json=b, headers=h, timeout=120, **k)
f64 = lambda f: base64.b64encode(open(FX + f, "rb").read()).decode()
def upload(f, h=H, ctype=None):
    return httpx.post(G + "/v1/files", files={"file": (f, open(FX + f, "rb"), ctype or "application/octet-stream")}, data={"purpose": "user_data"}, headers=h, timeout=60)
import os, sys as _sys; os.environ.setdefault("AUA_DATA", "/tmp/aua_d"); _sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")); import keystore
keystore.update(keystore.verify(K)["id"], delegate_tenants=True)
# --- embeddings
r = P("/v1/embeddings", {"model": "aurora-embed-m3", "input": ["a", "b"]}); d = r.json()
t("embeddings float 2x1024", r.status_code == 200 and len(d["data"]) == 2 and len(d["data"][0]["embedding"]) == 1024)
r = P("/v1/embeddings", {"input": "a", "encoding_format": "base64"}); t("embeddings base64 (openai SDK default)", r.status_code == 200 and len(base64.b64decode(r.json()["data"][0]["embedding"])) == 4096)
t("embeddings dimensions -> 400", P("/v1/embeddings", {"input": "a", "dimensions": 256}).status_code == 400)
t("embeddings token arrays -> 400", P("/v1/embeddings", {"input": [[1, 2, 3]]}).status_code == 400)
# --- files
u = upload("native.pdf", ctype="application/pdf"); fid = u.json().get("id"); t("files multipart upload", u.status_code == 200 and fid and u.json()["bytes"] > 0)
t("files list/get/content", fid in [x["id"] for x in httpx.get(G + "/v1/files", headers=H).json()["data"]] and httpx.get(G + "/v1/files/" + fid, headers=H).json()["filename"] == "native.pdf" and httpx.get(G + "/v1/files/%s/content" % fid, headers=H).content.startswith(b"%PDF"))
t("files tenant isolation (other tenant 404)", httpx.get(G + "/v1/files/" + fid, headers={**H, "X-Aurora-Tenant": "other"}).status_code == 404)
t("files without scope -> 403", httpx.get(G + "/v1/files", headers=HB).status_code == 403)
t("files traversal id -> 404", httpx.get(G + "/v1/files/..%2F..%2Fetc%2Fpasswd", headers=H).status_code == 404)
bad = httpx.post(G + "/v1/files", files={"file": ("x.pdf", b"not pdf", "application/pdf")}, headers=H); t("files magic mismatch -> 400", bad.status_code == 400)
t("files exe rejected", httpx.post(G + "/v1/files", files={"file": ("x.exe", b"MZ", "application/octet-stream")}, headers=H).status_code == 400)
# --- documents
r = P("/v1/documents/analyze", {"files": [{"file_id": fid}], "input": "What is the slab thickness?"}); d = r.json()
t("document QA: evidence verified + answer + grounded", r.status_code == 200 and d["status"] == "completed" and d["evidence"][0]["verified"] and "18 cm" in d["answer"] and d["validation"]["numbers_grounded_in_evidence"], d.get("answer"))
t("document QA engines used", {"rc/pdf.read", "rc/research.search"} <= set(d["engines_used"]) and any(e.startswith("aurora-core") for e in d["engines_used"]), d["engines_used"])
r = P("/v1/documents/analyze", {"files": [{"file_id": fid}], "input": "Who is the architect of the building?"}); d = r.json()
t("document QA abstains without evidence", r.status_code == 200 and d["status"] == "abstained")
r = P("/v1/documents/analyze", {"files": [{"data_base64": f64("scan.pdf"), "filename": "scan.pdf"}], "input": "total volume"}); d = r.json()
t("scanned PDF -> OCR -> evidence", d["status"] == "completed" and "46.224" in json.dumps(d["evidence"]) and d["document"]["pages"][0]["status"] == "ocr_text", d.get("answer"))
r = P("/v1/documents/analyze", {"files": [{"file_id": fid}], "options": {"extract": ["area_m2", "thickness_cm", "invented"]}}); d = r.json()
ex = d.get("extraction", {}); t("structured extraction: grounded flags", ex.get("thickness_cm", {}).get("grounded") is True and ex.get("invented", {}).get("grounded") is False, ex)
# --- images
r = P("/v1/images/analyze", {"files": [{"data_base64": f64("ocr.png"), "filename": "ocr.png"}], "input": "Qual o texto escrito na imagem?"}); d = r.json()
t("image: vision(sim) + OCR(real) cross-check", r.status_code == 200 and d["vision"]["status"] == "observed" and "46.224" in d["ocr"]["text"] and d["validation"]["vision_answer_found_in_ocr"], d.get("validation"))
t("image without 'vision' scope -> 403", P("/v1/images/analyze", {"files": [{"data_base64": f64("ocr.png"), "filename": "o.png"}]}, HB).status_code == 403)
st = httpx.get(C + "/v1/guardian/status", headers=CH).json(); t("lease released after vision (active 0, leases 0)", st["active"] == 0 and st["scheduler"]["leases"] == 0, st["scheduler"])
# --- orchestration
r = P("/v1/aurora/run", {"input": "Preciso do volume de betão de uma laje de 240 m2 com espessura 18 cm e 7% de desperdício"}); d = r.json()
t("orchestrate concrete: deterministic 46.224, grounded", d["status"] == "completed" and d["result"]["total_volume_m3"] == "46.224" and d["parsed"]["grounded"] and d["deterministic"], d.get("answer"))
r = P("/v1/aurora/run", {"input": "volume de betão laje de 240 m2"}); d = r.json(); t("orchestrate concrete missing thickness -> abstain (no guess)", d["status"] == "abstained")
r = P("/v1/aurora/run", {"input": "Calcula o volume de betão desta laje", "files": [{"data_base64": f64("slab.pdf"), "filename": "slab.pdf"}]}); d = r.json()
t("multi-engine PDF -> extract -> concrete", d["status"] == "completed" and d["result"]["total_volume_m3"] == "46.224" and d["plan"] == ["document", "extract:concrete", "concrete"] and len(d["engines_used"]) >= 3, (d["plan"], d["engines_used"]))
csvb = base64.b64encode(open(FX + "t.csv", "rb").read()).decode()
r = P("/v1/aurora/run", {"input": "soma de volume onde element = slab", "files": [{"data_base64": csvb, "filename": "t.csv"}]}); d = r.json()
t("table: exact sum via rc_table", d["status"] == "completed" and d["result"]["value"] == "266/5" and d["engines_used"] == ["rc/table.analyze"], d.get("answer"))
r = P("/v1/aurora/run", {"input": "Calcula a derivada em x=1 com nós 0,1,2 e valores 0,1,4"}); d = r.json()
t("science: exact derivative + limitation notice", d["status"] == "completed" and d["result"]["value"] == "2" and d["limitations"], d.get("answer"))
r = P("/v1/aurora/run", {"input": "Olá, como estás?"}); d = r.json(); t("fallback chat labelled non-deterministic", d["plan"] == ["chat"] and any("sem verificação" in x for x in d["limitations"]))
r = P("/v1/aurora/run", {"input": "x", "files": [{"data_base64": base64.b64encode(b"MZ").decode(), "filename": "a.bin"}]}); t("unsupported file kind -> 400", r.status_code == 400)
r = P("/v1/aurora/run", {"input": "x", "files": [{"data_base64": f64("slab.pdf"), "filename": "s.pdf"}]}, HB); t("orchestrate pdf without documents scope -> 403", r.status_code == 403)
r = P("/v1/aurora/run", {"input": "q", "options": {"max_steps": 1, "engines": ["chat", "chat"]}}); t("step budget enforced -> 400", r.status_code == 400 and r.json()["error"]["code"] == "step_limit_exceeded")
r = P("/v1/aurora/run", {"input": "x", "files": [{"data_base64": base64.b64encode(b"ISO-10303-21;\nEND-ISO-10303-21;\n").decode(), "filename": "m.ifc"}], "options": {"engines": ["plans"]}}); t("plans: honest failure (engine not built here)", r.status_code in (400, 502), r.status_code)
# --- memory isolation
t("memory put", P("/v1/aurora/memory", {"action": "put", "name": "obra1", "text": "A obra da Rua X usa betão C25/30 na fundação"}).status_code == 200)
t("memory search same tenant", P("/v1/aurora/memory", {"action": "search", "query": "betão fundação"}).json()["status"] == "evidence")
t("memory other tenant sees nothing", P("/v1/aurora/memory", {"action": "search", "query": "betão fundação"}, {**H, "X-Aurora-Tenant": "u2"}).json()["status"] == "abstained")
# --- tasks
# F02 (Gate A): an unnamed "7%" abstains (unexplained_quantity); the waste must be named.
r = P("/v1/tasks", {"type": "orchestrate", "input": {"input": "volume de betão laje 240 m2 espessura 18 cm desperdício 7%"}}); tid = r.json()["id"]
for _ in range(20):
    s = httpx.get(G + "/v1/tasks/" + tid, headers=H).json()
    if s["status"] in ("completed", "failed"): break
    time.sleep(0.5)
t("task orchestrate completes with progress=1", r.status_code == 202 and s["status"] == "completed" and s["progress"] == 1.0 and s["result"]["result"]["total_volume_m3"] == "46.224")
r = P("/v1/tasks", {"type": "chat", "input": {"model": "aurora-fast", "messages": [{"role": "user", "content": "SLOWFOREVER"}]}}); tid = r.json()["id"]; time.sleep(1.5)
d = httpx.delete(G + "/v1/tasks/" + tid, headers=H).json(); time.sleep(2.5); st = httpx.get(C + "/v1/guardian/status", headers=CH).json()
t("task cancel -> core request cancelled, slot freed", d["status"] == "cancelled" and st["active"] == 0, (d["status"], st["active"], st["counters"]["cancelled"]))
# --- limits (per key, steps vs independent, concurrency)
import subprocess, os
def mk(**kw):
    code = "import keystore;print(keystore.create('lim',('chat',),%d,**%r)[0])" % (kw.pop("rate"), kw)
    return subprocess.check_output([sys.executable, "-c", code], env={**os.environ, "AUA_DATA": os.environ.get("AUA_DATA", "/tmp/aua_d"), "AUA_LOGS": os.environ.get("AUA_LOGS", "/tmp/aua_l")}, cwd=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")).decode().strip()
kl = mk(rate=2, rate_steps=50, max_steps=4, max_conc=1); HL = {"Authorization": "Bearer " + kl}
m = {"model": "aurora-fast", "messages": [{"role": "user", "content": "x"}]}
r1 = P("/v1/chat/completions", m, HL); turn = r1.headers.get("x-aurora-turn"); t("first request issues a turn id", r1.status_code == 200 and turn)
codes = [P("/v1/chat/completions", m, {**HL, "X-Aurora-Turn": turn}).status_code for _ in range(5)]
t("tool-turn steps pass beyond rate_chat=2, capped by max_steps=4", codes[:4] == [200] * 4 and codes[4] == 429, codes)
codes = [P("/v1/chat/completions", m, HL).status_code for _ in range(3)]; t("independent requests limited by rate_chat", 429 in codes, codes)
t("forged turn id does not bypass limits", P("/v1/chat/completions", m, {**HL, "X-Aurora-Turn": "turn_" + "0" * 20}).status_code == 429)
# CHANGED CHECK (2026-12-04): the original fired two fast requests and relied on them overlapping by chance (the stub answers
# at once). It failed twice on d26e770 (PR #2 branch) with {0: 200, 1: 200}; the cause was a real time-of-check/time-of-use gap in Guard
# (cap checked before the body await, slot reserved after it), fixed in app.py and covered deterministically by
# tests/test_p2_conc_cap.py. Same criterion, no race: request 1 is held in flight (SLOWFOREVER, client gives up after 3 s),
# request 2 is sent while it is held and must get 429; after request 1 leaves, the slot is free again.
k2 = mk(rate=100, max_conc=1); H2 = {"Authorization": "Bearer " + k2}; out = {}
def held():
    try: out["held"] = httpx.post(G + "/v1/chat/completions", json={"model": "aurora-fast", "messages": [{"role": "user", "content": "SLOWFOREVER"}]}, headers=H2, timeout=3).status_code
    except httpx.TimeoutException: out["held"] = "client_timeout"
th = threading.Thread(target=held); th.start(); time.sleep(1.0)
out["second"] = P("/v1/chat/completions", m, H2).status_code; th.join(); time.sleep(2.5)
out["after"] = P("/v1/chat/completions", m, H2).status_code
t("per-key concurrency cap (max_conc=1) -> one 429", out["second"] == 429 and out["held"] == "client_timeout" and out["after"] == 200, out)
# --- misc security
t("upload >12MB -> 413", httpx.post(G + "/v1/files", content=b"x" * (13 * 1024 * 1024), headers={**H, "content-type": "application/json"}, timeout=60).status_code == 413)
t("chat body >1.8MB -> 413", httpx.post(G + "/v1/chat/completions", content=b"x" * 1_900_000, headers=H, timeout=30).status_code == 413)
log = open(os.path.join(os.environ.get("AUA_LOGS", "/tmp/aua_l"), "gateway.log")).read(); t("log has no keys/bodies/file ids", "cpk_" not in log and "chavedatuaaurora_" not in log and "testcorekey" not in log and "file-" not in log)
t("worker not reachable without token", httpx.post("http://127.0.0.1:8002/run", json={"op": "status"}).status_code == 401)
t("delete file wipes it", httpx.delete(G + "/v1/files/" + fid, headers=H).json()["deleted"] and httpx.get(G + "/v1/files/" + fid, headers=H).status_code == 404)
# --- gateway: client disconnect cancels the work and frees the core slot (stub holds the request until cancelled)
try: httpx.post(G + "/v1/chat/completions", json={"model": "aurora-fast", "messages": [{"role": "user", "content": "SLOWFOREVER"}]}, headers=H, timeout=1.5)
except httpx.TimeoutException: pass
time.sleep(2.5); _s = httpx.get(C + "/v1/guardian/status", headers=CH).json()
t("gateway: client disconnect frees the core slot (active=0)", _s["active"] == 0, _s["active"])
# --- server-authenticated isolation (key id, not label / client header)
_a, _ia = keystore.create("same-label", ["chat", "files"], 100); _b, _ib = keystore.create("same-label", ["chat", "files"], 100)
HA = {"Authorization": "Bearer " + _a}; HBb = {"Authorization": "Bearer " + _b}
_f = httpx.post(G + "/v1/files", files={"file": ("n.csv", b"a,b\n1,2\n", "text/csv")}, data={"purpose": "user_data"}, headers=HA).json()["id"]
t("same label, different key id: no cross-access", httpx.get(G + "/v1/files/" + _f, headers=HBb).status_code == 404 and httpx.get(G + "/v1/files/" + _f, headers=HA).status_code == 200)
t("tenant header on non-delegating key -> 400 (fail closed)", httpx.get(G + "/v1/files", headers={**HA, "X-Aurora-Tenant": "victim"}).status_code == 400)
t("malformed tenant -> 400", httpx.get(G + "/v1/files", headers={**H, "X-Aurora-Tenant": "../x y"}).status_code == 400)
keystore.revoke(_ia); keystore.revoke(_ib)
# --- scope enforcement on async tasks (chat-only key must not run orchestrate/calculation)
import os; os.environ.setdefault("AUA_DATA", "/tmp/aua_d"); sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")); import keystore
_k, _i = keystore.create("scopetest", ["chat"], 10); HC = {"Authorization": "Bearer " + _k}
r1 = P("/v1/tasks", {"type": "orchestrate", "input": {"input": "x"}}, HC); r2 = P("/v1/tasks", {"type": "calculation", "input": {}}, HC); keystore.revoke(_i)
t("tasks: orchestrate/calculation need their own scope", r1.status_code == 403 and r2.status_code == 403, (r1.status_code, r2.status_code))

print(sum(res), "/", len(res)); sys.exit(0 if all(res) else 1)
