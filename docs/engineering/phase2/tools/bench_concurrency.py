"""Concurrency benchmark for the isolated integration stack (integration_stack.py up --stub v2). Loopback only.
THE MODEL IS SIMULATED (stub_ollama_v2_SIMULATED.py, fixed delay STUB_DELAY). Results measure Aurora's admission,
queueing and isolation architecture. They are NOT model or GPU performance and must never be reported as such.

  python -B bench_concurrency.py --key /tmp/aua_keys --out result.json [--levels 1,5,10,25,50,100] [--label before]
          [--only f04,calc,chat,mixed,calcbackoff,worker,reverse,tasks,cancel,free_text_hung,hung,down] [--calc-seconds 5] [--chat-seconds 20]
          [--nocalc keyfile --nochat keyfile]   (needed by 'reverse')
core_exec counts only the last 1024 requests the Guardian kept (its ring buffer), so at high rates it covers the end of a level.

--key: one gateway token per line (many clients, each within its own per-key limits); the LAST one is the calc client.
Every calculation uses distinct inputs and its answer is checked against those inputs (cross-result detection).
"""
import argparse, json, os, signal, socket, subprocess, threading, time, urllib.request
from decimal import Decimal
from pathlib import Path

GW, CORE, SIMU = "http://127.0.0.1:8001", "http://127.0.0.1:8000", "http://127.0.0.1:11434"
CORE_KEY = "testcorekey"
PIDS = Path("/tmp/aua_integration_stack.pids")
KEYS = []
_seq = [0]; _seq_lock = threading.Lock()


def req(method, url, body=None, key=None, timeout=240):
    h = {"content-type": "application/json"}
    if key: h["authorization"] = "Bearer " + key
    t0 = time.monotonic(); r = urllib.request.Request(url, json.dumps(body).encode() if body is not None else None, h, method=method)
    out = {"t0": t0, "status": None, "code": None, "layer": None, "body": None}
    try:
        with urllib.request.urlopen(r, timeout=timeout) as f:
            out["status"] = f.status; raw = f.read(); out["qms"] = f.headers.get("x-aurora-queue-ms")
    except urllib.error.HTTPError as e:
        out["status"] = e.code; raw = e.read(); out["layer"] = e.headers.get("x-aurora-busy-layer")
    except Exception as e:
        out["status"] = type(e).__name__; raw = b""
    out["t1"] = time.monotonic(); out["s"] = out["t1"] - t0
    try: out["body"] = json.loads(raw) if raw else None
    except ValueError: out["body"] = None
    if out["status"] != 200 and isinstance(out["body"], dict):
        err = out["body"].get("error"); out["code"] = (err.get("code") if isinstance(err, dict) else None) or out["body"].get("detail")
    return out


def pct(v, q):
    v = sorted(v); return round(v[min(len(v) - 1, int(q * len(v)))], 4) if v else None


def summary(rows, wall):
    ok = [r["s"] for r in rows if r["status"] == 200]
    by = {}
    for r in rows:
        k = "%s|%s|%s" % (r["status"], r.get("code") or "", r.get("layer") or ""); by[k] = by.get(k, 0) + 1
    out = {"n": len(rows), "ok": len(ok), "error_rate": round(1 - len(ok) / len(rows), 3) if rows else None, "status|code|layer": by,
           "latency_s_ok": {"n": len(ok), "p50": pct(ok, .5), "p95": pct(ok, .95), "p99": pct(ok, .99), "max": round(max(ok), 4) if ok else None},
           "throughput_ok_per_s": round(len(ok) / wall, 2) if wall else None, "wall_s": round(wall, 2)}
    wrong = [r for r in rows if r.get("wrong")]
    if any("wrong" in r for r in rows): out["cross_or_wrong_results"] = len(wrong)
    return out


# ---------------------------------------------------------------- requests
def chat(i):
    return req("POST", GW + "/v1/chat/completions", {"model": "aurora-fast", "messages": [{"role": "user", "content": "bench %d" % i}]}, KEYS[i % len(KEYS)])


def _calc_inputs():
    with _seq_lock: _seq[0] += 1; n = _seq[0]
    a = Decimal(100 + n % 9000) + Decimal(n % 997) / 1000; t = Decimal(5 + n % 60) + Decimal(n % 7) / 10; e = Decimal(n % 11)
    return a, t, e


def _check(r, a, t, e, result_key):
    if r["status"] != 200: return r
    res = (r["body"] or {}).get(result_key) if result_key else r["body"]
    base = a * t / Decimal(100); total = base * (1 + e / Decimal(100))
    try: r["wrong"] = not (Decimal(res["base_volume_m3"]) == base and Decimal(res["total_volume_m3"]) == total and Decimal(res["extra_percent"]) == e)
    except (TypeError, KeyError, ArithmeticError): r["wrong"] = True
    return r


def calc_gw(key=None):
    a, t, e = _calc_inputs()
    r = req("POST", GW + "/v1/calculations", {"operation": "concrete_volume", "inputs": {"area_m2": str(a), "thickness_cm": str(t), "extra_percent": str(e)}}, key or KEYS[-1])
    return _check(r, a, t, e, "result")


def calc_core():
    a, t, e = _calc_inputs()
    return _check(req("POST", CORE + "/v1/compute/concrete-volume", {"area_m2": str(a), "thickness_cm": str(t), "extra_percent": str(e)}, CORE_KEY), a, t, e, None)


# ---------------------------------------------------------------- server-side observations
def core_intervals(t_start, t_end):
    """Max number of overlapping executions per Core path whose exec window starts in [t_start, t_end] (Guardian timing)."""
    r = req("GET", CORE + "/v1/guardian/status?intervals=1", key=CORE_KEY, timeout=5)
    rows = (r["body"] or {}).get("intervals") if r["status"] == 200 else None
    if rows is None: return "unavailable at this commit"
    out = {}
    for path in {x["path"] for x in rows}:
        ev = []
        for x in rows:
            if x["path"] == path and t_start <= x["exec_start"] <= t_end:
                ev += [(x["exec_start"], 1), (x["exec_start"] + x["exec_ms"] / 1000, -1)]
        cur = mx = 0
        for _, d in sorted(ev, key=lambda z: (z[0], z[1])): cur += d; mx = max(mx, cur)
        q = [x["queue_ms"] for x in rows if x["path"] == path and t_start <= x["exec_start"] <= t_end]
        if q: out[path] = {"n": len(q), "max_concurrent_exec": mx, "core_queue_ms": {"p50": pct(q, .5), "p95": pct(q, .95), "max": round(max(q), 1)}}
    return out


def sim_reset(): req("DELETE", SIMU + "/_sim/stats", timeout=3)
def sim_stats():
    r = req("GET", SIMU + "/_sim/stats", timeout=3); return r["body"] if r["status"] == 200 else None


class Sampler(threading.Thread):
    """CPU and RSS of the stack processes every 100 ms (psutil)."""
    def __init__(self):
        super().__init__(daemon=True); self.stop = threading.Event(); self.cpu = []; self.rss = []
        import psutil; self.ps = psutil; self.procs = []
        for pid in (json.loads(PIDS.read_text()) if PIDS.exists() else []):
            try: p = psutil.Process(pid); self.procs += [p] + p.children(recursive=True)
            except psutil.Error: pass
        for p in self.procs:
            try: p.cpu_percent(None)
            except psutil.Error: pass

    def run(self):
        while not self.stop.is_set():
            c = m = 0
            for p in self.procs:
                try: c += p.cpu_percent(None); m += p.memory_info().rss
                except self.ps.Error: pass
            self.cpu.append(c); self.rss.append(m / 2**20); self.stop.wait(0.1)

    def result(self):
        return {"cpu_percent_mean": round(sum(self.cpu) / len(self.cpu), 1) if self.cpu else None, "cpu_percent_max": round(max(self.cpu), 1) if self.cpu else None,
                "rss_mb_max": round(max(self.rss), 1) if self.rss else None, "host_cpus": os.cpu_count()}


def measured(fn):
    sim_reset(); smp = Sampler(); smp.start(); t0 = time.monotonic()
    out = fn()
    t1 = time.monotonic(); smp.stop.set(); smp.join()
    out["resources"] = smp.result(); out["core_exec"] = core_intervals(t0, t1); out["model_server_SIMULATED"] = sim_stats(); return out


# ---------------------------------------------------------------- load patterns
def closed_loop(fn, n, seconds, backoff=0.0):
    """n concurrent clients, each sending requests back to back for `seconds` (backoff after a non-200)."""
    rows, lock = [], threading.Lock(); end = time.monotonic() + seconds
    def client(i):
        while time.monotonic() < end:
            r = fn(i)
            with lock: rows.append(r)
            if r["status"] != 200 and backoff: time.sleep(backoff)
    ts = [threading.Thread(target=client, args=(i,)) for i in range(n)]; t = time.monotonic()
    [x.start() for x in ts]; [x.join() for x in ts]
    return rows, time.monotonic() - t


def open_loop(fn, every, stop):
    """Fires fn every `every` seconds in its own thread until stop is set: arrivals do not depend on response times."""
    rows, lock, ts = [], threading.Lock(), []
    def one():
        r = fn()
        with lock: rows.append(r)
    while not stop.is_set():
        th = threading.Thread(target=one); th.start(); ts.append(th); stop.wait(every)
    [x.join() for x in ts]
    return rows


def scenario_mixed(n, seconds):
    stop, holder = threading.Event(), {}
    p = threading.Thread(target=lambda: holder.update(rows=open_loop(calc_gw, 0.1, stop))); p.start()
    rows, wall = closed_loop(chat, n, seconds, backoff=0.5)
    stop.set(); p.join()
    return {"chats": summary(rows, wall), "calc_probes_open_loop_10_per_s": summary(holder["rows"], wall)}


def scenario_f04():
    """The audit's probe E (05-BENCHMARKS §1.3): two slow chats from ONE key in flight, then one calculation from another key.
    Run with STUB_DELAY=15 to match the audit's 15 s chats."""
    out = {}
    for name, fn in (("calc_via_gateway", calc_gw), ("calc_direct_core", calc_core)):
        lat = []
        for rep in range(3):
            holder = []
            ts = [threading.Thread(target=lambda: holder.append(req("POST", GW + "/v1/chat/completions",
                  {"model": "aurora-fast", "messages": [{"role": "user", "content": "SLOW"}]}, KEYS[0]))) for _ in (0, 1)]
            [t.start() for t in ts]; time.sleep(1.0)
            r = fn(); lat.append({"status": r["status"], "ms": round(r["s"] * 1000, 1), "core_queue_ms": r.get("qms"), "code": r["code"], "layer": r["layer"],
                                  "wrong": r.get("wrong")})
            [t.join() for t in ts]; lat[-1]["chat_status"] = [h["status"] for h in holder]
        out[name] = lat
    idle = [calc_gw() for _ in range(50)]
    out["calc_via_gateway_idle_50_sequential"] = summary(idle, sum(r["s"] for r in idle))
    return out


def scenario_cancel():
    before = req("GET", CORE + "/v1/guardian/status", key=CORE_KEY)["body"]["counters"]
    body = json.dumps({"model": "aurora-fast", "messages": [{"role": "user", "content": "cancel me"}]}).encode()
    s = socket.create_connection(("127.0.0.1", 8001))
    s.sendall(b"POST /v1/chat/completions HTTP/1.1\r\nHost: x\r\nAuthorization: Bearer " + KEYS[0].encode() + b"\r\nContent-Type: application/json\r\nContent-Length: "
              + str(len(body)).encode() + b"\r\n\r\n" + body)
    time.sleep(0.5); s.close(); time.sleep(3)
    st = req("GET", CORE + "/v1/guardian/status", key=CORE_KEY)["body"]
    after = calc_gw(); chat_after = chat(1)
    return {"core_cancelled_delta": st["counters"]["cancelled"] - before["cancelled"], "core_active_after": st["active"],
            "calc_after_cancel": {"status": after["status"], "ms": round(after["s"] * 1000, 1), "wrong": after.get("wrong")},
            "chat_after_cancel": {"status": chat_after["status"], "s": round(chat_after["s"], 2)}}


def _stub_pgid(): return json.loads(PIDS.read_text())[0]


def scenario_hung():
    """Model server accepts connections but never answers (SIGSTOP on the simulated Ollama). Two chats hang; calcs are probed for 35 s."""
    os.killpg(_stub_pgid(), signal.SIGSTOP)
    try:
        holder = []
        ts = [threading.Thread(target=lambda i=i: holder.append(chat(i))) for i in (0, 1)]; [t.start() for t in ts]; time.sleep(1.0)
        stop = threading.Event(); probes = {}
        th = threading.Thread(target=lambda: probes.update(rows=open_loop(calc_gw, 1.0, stop))); th.start()
        time.sleep(35); stop.set(); th.join()
        ready = req("GET", GW + "/ready", key=KEYS[-1], timeout=10); health = req("GET", GW + "/health", key=KEYS[-1], timeout=10)
        out = {"calc_probes_1_per_s_during_hang": summary(probes["rows"], 35), "gateway_ready_status": ready["status"], "gateway_ready_body": ready["body"], "gateway_health_status": health["status"]}
    finally:
        os.killpg(_stub_pgid(), signal.SIGCONT)
    [t.join(timeout=240) for t in ts]
    out["hung_chats"] = [{"status": h["status"], "code": h["code"], "seconds_to_answer": round(h["s"], 2)} for h in holder]
    rec = chat(7); st = req("GET", CORE + "/v1/guardian/status", key=CORE_KEY)["body"]
    out["recovery_after_resume"] = {"chat_status": rec["status"], "chat_s": round(rec["s"], 2), "core_inference_active": st["active"],
                                    "core_inference_waiting": sum(st["scheduler"]["waiting"].values())}
    out["aurora_run_concrete_during_hang"] = "see scenario 'free_text_hung'"
    return out


TEXT = "Volume de betão de uma laje com área 240 m2 e espessura 18 cm, desperdício 7%"


def aurora_run_concrete(key=None):
    return req("POST", GW + "/v1/aurora/run", {"input": TEXT}, key or KEYS[-1], timeout=300)


def scenario_free_text_hung():
    """Free-text concrete (/v1/aurora/run) needs the model by design (LLM confirmation). With the model hung it must fail or
    abstain explicitly within the configured deadlines, never hang forever and never return a computed value without confirmation."""
    os.killpg(_stub_pgid(), signal.SIGSTOP)
    try: r = aurora_run_concrete()
    finally: os.killpg(_stub_pgid(), signal.SIGCONT)
    b = r["body"] if isinstance(r["body"], dict) else {}
    return {"status": r["status"], "code": r["code"], "seconds": round(r["s"], 2), "run_status": b.get("status"), "deterministic": b.get("deterministic")}


def _task(kind, inp, key):
    r = req("POST", GW + "/v1/tasks", {"type": kind, "input": inp}, key)
    if r["status"] != 202: return r, None
    tid = r["body"]["id"]; t0 = time.monotonic()
    while time.monotonic() - t0 < 120:
        g = req("GET", GW + "/v1/tasks/" + tid, key=key)
        if g["status"] == 200 and g["body"]["status"] in ("completed", "failed", "cancelled"): return r, {"status": g["body"]["status"], "s": time.monotonic() - t0, "body": g["body"]}
        time.sleep(0.05)
    return r, {"status": "pending_after_120s", "s": 120}


def scenario_tasks():
    """Calculation submitted as a TASK by the same client that has slow chat tasks open."""
    key = KEYS[1]; slow = [req("POST", GW + "/v1/tasks", {"type": "chat", "input": {"model": "aurora-fast", "messages": [{"role": "user", "content": "slow %d" % i}]}}, key) for i in range(4)]
    time.sleep(0.5)
    a, e_, t = _calc_inputs()
    sub, fin = _task("calculation", {"operation": "concrete_volume", "inputs": {"area_m2": str(a), "thickness_cm": str(t), "extra_percent": str(e_)}}, key)
    ok = None
    if fin and fin["status"] == "completed":
        res = fin["body"]["result"]["result"]; base = a * t / Decimal(100)
        ok = Decimal(res["base_volume_m3"]) == base and Decimal(res["total_volume_m3"]) == base * (1 + e_ / Decimal(100))
    return {"slow_chat_tasks_submitted": [x["status"] for x in slow], "calc_task_submit": sub["status"], "calc_task_submit_code": sub["code"],
            "calc_task_final": fin and {"status": fin["status"], "seconds": round(fin["s"], 3)}, "calc_task_result_matches_inputs": ok}


def admin_session():
    """Authenticated admin session on the core (throwaway stack key)."""
    import http.cookiejar
    jar = http.cookiejar.CookieJar(); op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    r = op.open(urllib.request.Request(CORE + "/admin/api/login", json.dumps({"key": CORE_KEY}).encode(), {"content-type": "application/json", "origin": CORE}), timeout=10)
    csrf = json.loads(r.read())["csrf"]
    def get(path):
        t = time.monotonic()
        try:
            with op.open(urllib.request.Request(CORE + path, headers={"x-csrf-token": csrf}), timeout=30) as f: st = f.status; f.read()
        except urllib.error.HTTPError as e: st = e.code
        return {"status": st, "s": time.monotonic() - t, "code": None, "layer": None}
    return get


def scenario_reverse(n=100, seconds=10):
    """Reverse isolation: while n calc clients saturate the calc lane, chat, /ready and an authenticated admin call are probed;
    keys WITHOUT calc and WITHOUT chat scope send requests inside the same load and must never get a 200 (permission leaks)."""
    adm = admin_session(); stop = threading.Event(); probes = {"chat": [], "ready": [], "admin": [], "leak_calc_without_scope": [], "leak_chat_without_scope": []}
    def every(fn, period):
        def loop():
            while not stop.is_set(): fn(); stop.wait(period)
        return loop
    i_chat = [0]
    def one_chat(): i_chat[0] += 1; probes["chat"].append(chat(1000 + i_chat[0]))
    probers = [every(one_chat, 0.0), every(lambda: probes["ready"].append(req("GET", GW + "/ready", key=KEYS[-1], timeout=10)), 0.2),
               every(lambda: probes["admin"].append(adm("/admin/api/keys")), 0.2)]
    def leaker():
        while not stop.is_set():
            probes["leak_calc_without_scope"].append(calc_gw(NOCALC)); probes["leak_chat_without_scope"].append(req("POST", GW + "/v1/chat/completions",
                {"model": "aurora-fast", "messages": [{"role": "user", "content": "x"}]}, NOCHAT)); time.sleep(0.05)
    ths = [threading.Thread(target=p) for p in probers] + [threading.Thread(target=leaker)]; [t.start() for t in ths]
    rows, wall = closed_loop(lambda i: calc_gw(KEYS[i % len(KEYS)]), n, seconds)
    stop.set(); [t.join() for t in ths]
    out = {"calc_load": summary(rows, wall)}
    for k, v in probes.items(): out[k] = summary(v, wall)
    out["leaks_200"] = sum(1 for k in ("leak_calc_without_scope", "leak_chat_without_scope") for r in probes[k] if r["status"] == 200)
    return out


NOCALC = NOCHAT = None
FIXTURES = None
WORKER, WORKER_TOKEN = "http://127.0.0.1:8002/run", "integration-worker-token-not-secret-0000000000"   # throwaway stack token


def worker_direct(op, **params):
    t = time.monotonic(); r = urllib.request.Request(WORKER, json.dumps({"op": op, "params": params}).encode(), {"content-type": "application/json", "x-worker-token": WORKER_TOKEN})
    try:
        with urllib.request.urlopen(r, timeout=200) as f: st = f.status; f.read()
    except urllib.error.HTTPError as e: st = e.code
    except Exception as e: st = type(e).__name__
    return {"status": st, "s": round(time.monotonic() - t, 3)}


def scenario_worker():
    """A slow VISION job (simulated model, STUB_DELAY) runs through the gateway; meanwhile CPU-only document work is probed directly on the
    worker (table.analyze, pdf.read), through the gateway (/v1/aurora/memory: worker op without any model step) and an authenticated admin call."""
    import base64
    fx = lambda n: base64.b64encode(open(os.path.join(FIXTURES, n), "rb").read()).decode()
    holder = []
    th = threading.Thread(target=lambda: holder.append(req("POST", GW + "/v1/images/analyze", {"files": [{"data_base64": fx("ocr.png"), "filename": "ocr.png"}],
                                                                                                "input": "Describe the image"}, KEYS[0], timeout=300)))
    th.start(); time.sleep(1.5); adm = admin_session()
    out = {"table_direct": worker_direct("table.analyze", data=fx("t.csv"), operation="sum", column="volume", filter_column="element", equals="slab"),
           "pdf_read_direct": worker_direct("pdf.read", data=fx("native.pdf")),
           "memory_via_gateway": (lambda r: {"status": r["status"], "s": round(r["s"], 3), "code": r["code"], "layer": r["layer"]})(
               req("POST", GW + "/v1/aurora/memory", {"action": "list"}, KEYS[-1], timeout=200)),
           "admin_keys_core": (lambda r: {"status": r["status"], "s": round(r["s"], 3)})(adm("/admin/api/keys"))}
    th.join(timeout=300)
    out["vision_job"] = {"status": holder[0]["status"], "s": round(holder[0]["s"], 2), "code": holder[0]["code"]} if holder else None
    return out


def scenario_down():
    """Model server process killed (GPU/Ollama failure). Calcs, chat and health are probed. LAST scenario: the stub stays down."""
    os.killpg(_stub_pgid(), signal.SIGKILL); time.sleep(1)
    ch = chat(0); calcs = [calc_gw() for _ in range(30)]
    ready = req("GET", GW + "/ready", key=KEYS[-1], timeout=10); health = req("GET", GW + "/health", key=KEYS[-1], timeout=10)
    return {"chat": {"status": ch["status"], "code": ch["code"], "s": round(ch["s"], 3)}, "calcs_30_sequential": summary(calcs, sum(r["s"] for r in calcs)),
            "gateway_ready_status": ready["status"], "gateway_ready_body": ready["body"], "gateway_health_status": health["status"]}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--key", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--levels", default="1,5,10,25,50,100"); ap.add_argument("--label", default="")
    ap.add_argument("--only", default="f04,calc,chat,mixed,cancel"); ap.add_argument("--calc-seconds", type=float, default=5)
    ap.add_argument("--chat-seconds", type=float, default=20)
    ap.add_argument("--fixtures", help="directory with make_fixtures.py output (needed by 'worker')")
    ap.add_argument("--nocalc", help="file with a key WITHOUT the calc scope (leak test)"); ap.add_argument("--nochat", help="file with a key WITHOUT the chat scope")
    a = ap.parse_args(); KEYS[:] = open(a.key).read().split(); levels = [int(x) for x in a.levels.split(",")]; only = a.only.split(",")
    root = Path(__file__).resolve().parents[4]
    res = {"label": a.label, "commit": subprocess.run(["git", "-C", str(root), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip(),
           "tree_dirty": bool(subprocess.run(["git", "-C", str(root), "status", "--porcelain", "--", "server", "aurora_unified"], capture_output=True, text=True).stdout.strip()),
           "model": "SIMULATED (stub_ollama_v2_SIMULATED.py); not a model, not a GPU", "stub_delay_s": os.environ.get("STUB_DELAY", "unset: see stack"),
           "clients_keys": len(KEYS), "calc_seconds_per_level": a.calc_seconds, "chat_seconds_per_level": a.chat_seconds, "started": time.strftime("%Y-%m-%dT%H:%M:%S")}
    def save(): Path(a.out).write_text(json.dumps(res, indent=1))
    if "f04" in only: res["f04"] = measured(scenario_f04); save(); print("f04", json.dumps(res["f04"])[:400], flush=True)
    for kind in ("calc", "chat", "mixed"):
        if kind not in only: continue
        res[kind] = {}
        for n in levels:
            if kind == "calc": res[kind][n] = measured(lambda: summary(*closed_loop(lambda i: calc_gw(KEYS[i % len(KEYS)]), n, a.calc_seconds)))
            elif kind == "chat": res[kind][n] = measured(lambda: summary(*closed_loop(chat, n, a.chat_seconds, backoff=0.5)))
            else: res[kind][n] = measured(lambda: scenario_mixed(n, a.chat_seconds))
            save(); print(kind, n, json.dumps(res[kind][n])[:300], flush=True); time.sleep(2)
    global NOCALC, NOCHAT
    if a.nocalc: NOCALC = open(a.nocalc).read().strip()
    if a.nochat: NOCHAT = open(a.nochat).read().strip()
    if "calcbackoff" in only:
        res["calc_backoff_0_5s"] = {}
        for n in (64, 100):
            res["calc_backoff_0_5s"][n] = measured(lambda: summary(*closed_loop(lambda i: calc_gw(KEYS[i % len(KEYS)]), n, a.calc_seconds, backoff=0.5)))
            save(); print("calcbackoff", n, json.dumps(res["calc_backoff_0_5s"][n])[:300], flush=True)
    global FIXTURES
    FIXTURES = a.fixtures
    for name, fn in (("worker", scenario_worker), ("reverse", scenario_reverse), ("tasks", scenario_tasks), ("cancel", scenario_cancel), ("free_text_hung", scenario_free_text_hung),
                     ("hung", scenario_hung), ("down", scenario_down)):
        if name in only: res[name] = fn(); save(); print(name, json.dumps(res[name])[:400], flush=True)
    print("written", a.out)


if __name__ == "__main__":
    main()
