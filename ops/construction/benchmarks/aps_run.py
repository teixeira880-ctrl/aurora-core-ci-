"""Primeiro teste REAL Autodesk APS: envia um RVT por /v1/files e pergunta à Aurora (inferência real, Ollama local).
Uso: python aps_run.py TAG ficheiro.rvt"""
import json, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent)); sys.path.insert(0, str(HERE))
import aurora_real_test as art, diag_run as D, file_run as F   # noqa: E402

TAG = sys.argv[1]; FILE = Path(sys.argv[2]); D.TAG = TAG
OUT = HERE / ("diag%s_results.json" % TAG)
QS = ["Quantas paredes, pavimentos (lajes), portas e janelas tem este modelo, e qual a área total das paredes e dos pavimentos?",
      "Qual o volume total das paredes deste modelo?"]
if len(sys.argv) > 3 and sys.argv[3] == "mep":
    QS = ["Quantos aparelhos sanitários, equipamentos mecânicos, difusores e grelhas tem este modelo?",
          "Qual o comprimento total de tubagens e de condutas deste modelo?"]


def main():
    key = F.file_key(); procs, c0, base = art.start(); res = {"ficheiro": FILE.name, "bytes": FILE.stat().st_size, "results": []}
    import httpx
    c = httpx.Client(timeout=600, trust_env=False, headers={"Authorization": "Bearer " + key})
    try:
        t0 = time.monotonic()
        up = c.post(base + "/files", files={"file": (FILE.name, FILE.read_bytes(), "application/octet-stream")}, data={"purpose": "user_data"})
        D.log("upload http=%d %dms %s" % (up.status_code, (time.monotonic() - t0) * 1000, up.text[:160] if up.status_code != 200 else up.json().get("id")))
        if up.status_code != 200: return
        fid = up.json()["id"]
        for q in QS:
            r, ms = D.call(c, base, "/aurora/run", {"input": q, "files": [{"file_id": fid}], "options": {"memory": False, "system": D.SYSTEM}})
            j = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
            res["results"].append({"pergunta": q, "http": r.status_code, "ms": ms, "plan": j.get("plan"), "steps": j.get("steps"),
                                   "file": j.get("file"), "answer": j.get("answer") or j.get("error"), "limitations": j.get("limitations", [])})
            OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
            D.log("http=%d %dms engines=%s" % (r.status_code, ms, j.get("engines_used")))
            time.sleep(6.5)
        D.log("FIM")
    finally:
        art.stop(procs)


if __name__ == "__main__":
    main()
