"""Token streaming end to end with REAL inference: client -> Unified gateway -> Core stream lane (Guardian) -> 127.0.0.1:11434.
Measures, for the same question, time to first token (streamed) and time to the whole reply (not streamed); checks that
closing the stream aborts the generation at the inference server (its own counter, when it exposes /x/adapter-stats),
that the partial reply is stored as "cancelled" and kept out of the next turn's context, and that a key with max_conc=1
gets 429 while its stream is open. Runtime label as in e2e_conversations_real.py.

  python -B ops/e2e_stream_real.py <evidence.json> [runtime_label]
"""
import json, sys, threading, time
from pathlib import Path
import httpx
sys.path.insert(0, str(Path(__file__).resolve().parent))
from e2e_conversations_real import stack  # noqa: E402

OLLAMA = "http://127.0.0.1:11434"
Q = "Explica em três frases o que é o betão armado."
LONG = "Escreve um texto longo, com pelo menos 400 palavras, sobre a história da construção em Portugal."


def adapter_stats():
    try: return httpx.get(OLLAMA + "/x/adapter-stats", timeout=5, trust_env=False).json()
    except Exception: return None


def stream(cl, cid, text, stop_after=None, **kw):
    """Returns (events, t_first_delta, t_total). stop_after=n closes the connection after n deltas."""
    t0 = time.monotonic(); first = None; evs = []; deltas = 0
    with cl.stream("POST", "/v1/conversations/%s/messages" % cid, json=dict(content=text, stream=True, **kw)) as r:
        if r.status_code != 200: return [("http", {"status": r.status_code, "body": r.read().decode()[:300]})], None, time.monotonic() - t0
        ev = {}
        for line in r.iter_lines():
            if line.startswith("event: "): ev["event"] = line[7:]
            elif line.startswith("data: "): ev["data"] = json.loads(line[6:])
            elif not line and ev:
                evs.append((ev.get("event"), ev.get("data"))); ev = {}
                if evs[-1][0] == "message.delta":
                    deltas += 1
                    if first is None: first = time.monotonic() - t0
                    if stop_after and deltas >= stop_after: break
    return evs, first, time.monotonic() - t0


def main(out, label):
    ev = {"runtime_label": label, "started": time.strftime("%Y-%m-%dT%H:%M:%S"), "checks": {}, "measures": {}}
    with stack(extra={"e2e-one": {"max_conc": 1}}) as (g, ka, kb, _restart, more):
        A = httpx.Client(base_url=g, headers={"Authorization": "Bearer " + ka}, timeout=600, trust_env=False)
        O = httpx.Client(base_url=g, headers={"Authorization": "Bearer " + more["e2e-one"]}, timeout=600, trust_env=False)
        ev["checks"]["ready"] = A.get("/ready").status_code == 200
        A.post("/v1/conversations/%s/messages" % A.post("/v1/conversations", json={"mode": "fast"}).json()["id"], json={"content": "olá"})   # warm-up

        # 1. same question, whole vs streamed (fast mode = smaller model)
        cid = A.post("/v1/conversations", json={"mode": "fast"}).json()["id"]
        t0 = time.monotonic(); r = A.post("/v1/conversations/%s/messages" % cid, json={"content": Q}); whole = time.monotonic() - t0
        cid2 = A.post("/v1/conversations", json={"mode": "fast"}).json()["id"]
        evs, ttft, total = stream(A, cid2, Q)
        names = [e for e, _ in evs]; done = evs[-1][1] if names and names[-1] == "message.done" else {}
        text = "".join(d["text"] for e, d in evs if e == "message.delta")
        ev["measures"].update(whole_reply_seconds=round(whole, 2), stream_first_token_seconds=round(ttft or -1, 2), stream_total_seconds=round(total, 2),
                              stream_deltas=names.count("message.delta"), whole_answer=r.json().get("content"), streamed_answer=text, usage=done.get("usage"),
                              whole_usage=r.json().get("usage"), same_answer=r.json().get("content") == text)
        wt, st = (r.json().get("usage") or {}).get("completion_tokens") or 0, (done.get("usage") or {}).get("completion_tokens") or 0
        ev["measures"]["whole_tokens_per_second"] = round(wt / whole, 1) if wt else None
        ev["measures"]["stream_tokens_per_second"] = round(st / total, 1) if st else None
        ev["checks"]["stream_events_in_order"] = names[0] == "message.start" and names[-1] == "message.done" and names.count("message.delta") > 1
        ev["checks"]["deltas_equal_stored_reply"] = bool(text) and text == done.get("content") == \
            [m for m in A.get("/v1/conversations/" + cid2).json()["messages"] if m["id"] == done.get("message_id")][0]["content"]
        ev["checks"]["first_token_before_whole_reply"] = ttft is not None and ttft < whole
        ev["checks"]["usage_reported"] = bool(done.get("usage", {}).get("completion_tokens"))

        # 2. cancel: close after a few deltas -> the inference server aborts, partial stored as cancelled, next turn clean.
        #    Repeated: the Core's own capacity semaphore must be free after each cancel, not only the Guardian slot.
        for _ in range(3):
            c = A.post("/v1/conversations", json={"mode": "fast"}).json()["id"]; stream(A, c, LONG, stop_after=3); time.sleep(0.5)
        before = adapter_stats()
        cid3 = A.post("/v1/conversations", json={"mode": "fast"}).json()["id"]
        evs, _, t_cancel = stream(A, cid3, LONG, stop_after=5)
        time.sleep(2.0); after = adapter_stats()
        ev["measures"]["cancel_after_seconds"] = round(t_cancel, 2)
        if before is not None and after is not None:
            ev["measures"]["adapter_stats_before_after"] = [before, after]
            ev["checks"]["inference_server_aborted"] = after.get("aborted", 0) > before.get("aborted", 0)
        msgs = A.get("/v1/conversations/" + cid3).json()["messages"]
        part = [m for m in msgs if m["role"] == "assistant"]
        ev["checks"]["partial_stored_as_cancelled"] = len(part) == 1 and part[0]["status"] == "cancelled" and len(part[0]["content"]) > 0
        evs, _, _ = stream(A, cid3, "Responde só: ok.")
        done = evs[-1][1] if evs and evs[-1][0] == "message.done" else {}
        ev["checks"]["next_turn_after_cancel"] = bool(done.get("content"))
        path_roles = [m["role"] for m in A.get("/v1/conversations/" + cid3).json()["messages"] if m["id"] in A.get("/v1/conversations/" + cid3).json()["path"]]
        ev["checks"]["cancelled_turn_not_on_active_path"] = path_roles == ["user", "assistant"]

        # 3. max_conc=1: while the stream is open, a second request of the same key is refused with 429
        cid4 = O.post("/v1/conversations", json={"mode": "fast"}).json()["id"]
        seen, release = threading.Event(), threading.Event(); res = {}
        def hold():                                   # keeps the stream open (reading) until the probe is done
            with O.stream("POST", "/v1/conversations/%s/messages" % cid4, json={"content": LONG, "stream": True}) as r:
                for line in r.iter_lines():
                    if line.startswith("event: message.delta"): seen.set()
                    if release.is_set(): break
        th = threading.Thread(target=hold); th.start(); seen.wait(120)
        r2 = O.post("/v1/conversations/%s/messages" % cid4, json={"content": "x"}); res["second"] = r2.status_code
        res["second_error"] = (r2.json().get("error") or {}).get("code") if r2.status_code != 200 else None
        release.set(); th.join(60); time.sleep(1.5)
        r3 = O.get("/v1/conversations"); res["after_close"] = r3.status_code
        ev["measures"]["max_conc"] = res
        ev["checks"]["max_conc_429_during_stream"] = res["second"] == 429
        ev["checks"]["key_usable_after_stream_closed"] = res["after_close"] == 200
    ev["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    Path(out).write_text(json.dumps(ev, ensure_ascii=False, indent=1))
    print(json.dumps(ev["checks"], indent=1)); print(json.dumps({k: v for k, v in ev["measures"].items() if "answer" not in k}, ensure_ascii=False)[:1500])
    return 0 if all(ev["checks"].values()) else 1


if __name__ == "__main__": sys.exit(main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "real weights, CPU, container, non-production runtime"))
