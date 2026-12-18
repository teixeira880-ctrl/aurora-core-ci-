"""Exames AC-BTP com INFERÊNCIA REAL (Ollama local): pergunta → /v1/aurora/run com options.modo = "btp".
Uso: python btp_run.py TAG AC-BTP-01 [AC-BTP-02 ...]"""
import json, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent)); sys.path.insert(0, str(HERE))
import aurora_real_test as art, diag_run as D, file_run as F, btp_grade as G   # noqa: E402

TAG = sys.argv[1]; BENCH = sys.argv[2:] or ["AC-BTP-01"]; D.TAG = TAG
OUT = HERE / ("diag%s_results.json" % TAG)


def main():
    key = F.file_key(); procs, c0, base = art.start(); res = {"results": []}
    import httpx
    c = httpx.Client(timeout=300, trust_env=False, headers={"Authorization": "Bearer " + key})
    try:
        for name in BENCH:
            b = json.loads((HERE / (name + ".json")).read_text(encoding="utf-8")); sc = 0
            for it in b["itens"]:
                hist, ms_tot = [], 0
                for turno in it.get("turnos") or [it["pergunta"]]:   # várias mensagens: histórico = respostas reais anteriores
                    r, ms = D.call(c, base, "/aurora/run", {"input": turno, "options": dict({"memory": False, "historico": list(hist)}, **({"modo": b.get("modo", "btp")} if b.get("modo", "btp") else {}))})
                    j = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
                    hist += [{"role": "user", "content": turno},
                             {"role": "assistant", "content": j.get("answer") or "", "tool_calls": j.get("tool_calls") or []}]
                    ms_tot += ms; time.sleep(1)
                ms = ms_tot
                if not j.get("answer") and isinstance(j.get("error"), dict): j["answer"] = "ERRO: " + str(j["error"].get("message", ""))
                g, why, tool = G.grade(j, it["esperado"]); sc += 1 if g == "OK" else .5 if g == "PARCIAL" else 0
                res["results"].append({"benchmark": name, "id": it["id"], "http": r.status_code, "ms": ms, "grade": g, "why": why,
                                       "tool": tool, "tool_calls": j.get("tool_calls"), "answer": j.get("answer"), "plan": j.get("plan")})
                OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
                D.log("%s %s http=%d %-7s %-24s %6dms %s" % (name, it["id"], r.status_code, g, tool, ms, why[:90]))
                time.sleep(6.5)
            D.log("RESUMO %s: %.1f/%d = %.0f %%" % (name, sc, len(b["itens"]), 100 * sc / len(b["itens"])))
        D.log("FIM")
    finally:
        art.stop(procs)


if __name__ == "__main__":
    main()
