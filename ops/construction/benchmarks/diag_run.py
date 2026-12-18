"""Diagnóstico AURORA CONSTRUCTION com e sem memória — INFERÊNCIA REAL (Ollama local, aurora-pro).

1. Arranca Core + Gateway + worker (estado em C:\\temp\\aurora-run, mesma chave de teste).
2. Grava a base de conhecimento (argv[3], por omissão v3) (só unidades VALIDADO) na memória isolada.
3. Para cada item de AC-DIAG-02 (inédito) e AC-DIAG-01: pergunta via /v1/aurora/run com memory=false e memory=true,
   um pedido de cada vez, e corrige automaticamente (grade.py).
Resultados: diag_results.json (incremental) e diag.log.
"""
import json, sys, time
from pathlib import Path
import httpx

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))            # aurora_real_test.py (start/stop)
sys.path.insert(0, str(HERE))
import aurora_real_test as art                  # noqa: E402
import grade                                    # noqa: E402

SYSTEM = "Responde em português de Portugal."
TAG = sys.argv[1] if len(sys.argv) > 1 else ""
KB = sys.argv[3] if len(sys.argv) > 3 else "knowledge_v3.jsonl"
BENCH = [("AC-DIAG-0%s" % x if x.isdigit() else x) for x in (sys.argv[2] if len(sys.argv) > 2 else "2,1").split(",")]
OUT = HERE / ("diag%s_results.json" % TAG)


def log(m):
    line = time.strftime("%H:%M:%S") + "  " + m
    print(line, flush=True)
    with open(HERE / ("diag%s.log" % TAG), "a", encoding="utf-8") as f: f.write(line + "\n")


def call(c, base, path, body):
    for t in range(5):
        try:
            t0 = time.monotonic(); r = c.post(base + path, json=body)
            if r.status_code in (429, 502, 503, 504): raise httpx.HTTPError("HTTP %d %s" % (r.status_code, r.text[:160]))
            return r, int((time.monotonic() - t0) * 1000)
        except httpx.HTTPError as e:
            wait = 35 if "429" in str(e) else 10 * (t + 1)
            log("  tentativa %d falhou: %s; espera %ds" % (t + 1, e, wait)); time.sleep(wait)
    raise SystemExit("serviço indisponível — diagnóstico suspenso")


def main():
    units = [json.loads(l) for l in (HERE / KB).read_text(encoding="utf-8").splitlines() if l.strip()]
    ok = [u for u in units if u["estado_validacao"].startswith("VALIDADO")]
    benches = [json.loads((HERE / (n + ".json")).read_text(encoding="utf-8")) for n in BENCH]
    res = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {"results": []}
    done = {(r["benchmark"], r["id"], r["memory"]) for r in res["results"]}
    procs, c, base = art.start()
    try:
        for u in ok:
            r, _ = call(c, base, "/aurora/memory", {"action": "put", "name": u["id"].lower(), "text": art.ik.note_text(u)})
            if r.status_code != 200: log("  put %s -> %d %s" % (u["id"], r.status_code, r.text[:100]))
            time.sleep(6.5)                     # limite do gateway: 10 pedidos pesados/minuto por chave
        r, _ = call(c, base, "/aurora/memory", {"action": "list"})
        log("memória: %d notas" % len(r.json().get("notes", [])))
        for b in benches:
            for it in b["itens"]:
                for mem in (False, True):
                    if (b["benchmark"], it["id"], mem) in done: continue
                    r, ms = call(c, base, "/aurora/run", {"input": it["pergunta"], "options": {"memory": mem, "system": SYSTEM}})
                    body = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
                    ans = body.get("answer") or ""
                    g, why = grade.grade(ans, it["esperado"])
                    v = body.get("validation", {})
                    res["results"].append({"benchmark": b["benchmark"], "id": it["id"], "area": it["area"], "memory": mem,
                        "http": r.status_code, "status": body.get("status"), "deterministic": body.get("deterministic", False),
                        "plan": body.get("plan"), "memory_used": [n["name"] for n in body.get("memory_used", [])],
                        "references_grounded": v.get("references_grounded"), "ungrounded": v.get("ungrounded_references", []),
                        "ms": ms, "grade": g, "why": why, "answer": ans,
                        "calc_engine": (body.get("calc") or {}).get("engine"), "calc_params": (body.get("calc") or {}).get("params"),
                        "limitations": body.get("limitations", [])})
                    OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
                    log("%s %-3s mem=%-5s %-7s %6dms %s %s" % (b["benchmark"], it["id"], mem, g, ms, body.get("status"),
                        [n["name"] for n in body.get("memory_used", [])]))
                    time.sleep(6.5)
        for bn in BENCH:
            for mem in (False, True):
                rs = [r for r in res["results"] if r["benchmark"] == bn and r["memory"] == mem]
                sc = sum(1 if r["grade"] == "OK" else .5 if r["grade"] == "PARCIAL" else 0 for r in rs)
                log("RESUMO %s memória=%s: %.1f/%d = %.0f %%" % (bn, mem, sc, len(rs), 100 * sc / max(1, len(rs))))
        log("FIM")
    finally:
        art.stop(procs)


if __name__ == "__main__":
    main()
