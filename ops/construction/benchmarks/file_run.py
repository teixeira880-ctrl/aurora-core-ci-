"""AC-FILE-01: leitura de ficheiros com INFERÊNCIA REAL (Ollama local). Envia cada ficheiro em data_base64 para /v1/aurora/run.
Uso: python file_run.py TAG [pasta_dos_ficheiros]   (por omissão: ./fixtures)"""
import base64, json, os, subprocess, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent)); sys.path.insert(0, str(HERE))
import aurora_real_test as art, grade, diag_run as D   # noqa: E402

TAG = sys.argv[1] if len(sys.argv) > 1 else "file"
FX = Path(sys.argv[2]) if len(sys.argv) > 2 else HERE / "fixtures"
D.TAG = TAG
OUT = HERE / ("diag%s_results.json" % TAG)


SCOPES = ["chat", "calc", "orchestrate", "memory", "files", "documents", "vision", "plans"]


def file_key():
    """Chave de TESTE só de loopback, com permissão para ficheiros (a chave de teste base só tem chat/calc/orchestrate/memory).
    Criada antes de arrancar os serviços, no mesmo armazenamento de teste (C:\\temp\\aurora-run)."""
    kf = art.RUN / "secrets" / "chave_teste_ficheiros.txt"
    if kf.exists(): return kf.read_text(encoding="ascii").strip()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("AUA_", "AURORA_", "PYTHON"))}
    dummy = "x" * 43
    env.update(AUA_ROOT=str(art.ROOT), AUA_DATA=str(art.RUN / "data"), AUA_LOGS=str(art.RUN / "logs"), AUA_SECRET_DIR=str(art.RUN / "secrets"),
               AUA_SECRET_BACKEND="testfile", AURORA_API_KEY=dummy, AUA_CORE_KEY=dummy, AUA_WORKER_TOKEN=dummy)
    key = subprocess.check_output([art.PY, "-B", "-c",
        "import sys; sys.path.insert(0,'aurora_unified'); import keystore; print(keystore.create(sys.argv[1],scopes=sys.argv[2:],rate_chat=60)[0])",
        art.LABEL + "-ficheiros", *SCOPES], env=env, cwd=art.ROOT, text=True, timeout=20).strip()
    kf.parent.mkdir(parents=True, exist_ok=True); kf.write_text(key, encoding="ascii")
    return key


def main():
    b = json.loads((HERE / "AC-FILE-01.json").read_text(encoding="utf-8")); res = {"results": []}
    key = file_key()
    procs, c0, base = art.start()
    import httpx
    c = httpx.Client(timeout=300, trust_env=False, headers={"Authorization": "Bearer " + key})
    try:
        only = set(sys.argv[3].split(",")) if len(sys.argv) > 3 else None
        for it in b["itens"]:
            if only and it["id"] not in only: continue
            raw = (FX / it["ficheiro"]).read_bytes()
            body = {"input": it["pergunta"], "files": [{"filename": it["ficheiro"], "data_base64": base64.b64encode(raw).decode()}],
                    "options": {"memory": False, "system": D.SYSTEM}}
            try:
                r, ms = D.call(c, base, "/aurora/run", body)
            except SystemExit as e:   # motor indisponível neste PC: regista e continua
                res["results"].append({"benchmark": b["benchmark"], "id": it["id"], "ficheiro": it["ficheiro"], "http": 0, "grade": "ERRO",
                                       "why": str(e), "ms": 0, "answer": "", "limitations": []})
                D.log("%s %s %-22s ERRO %s" % (b["benchmark"], it["id"], it["ficheiro"], e)); continue
            j = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
            ans = j.get("answer") or ""
            if not ans and isinstance(j.get("error"), dict): ans = "ERRO: " + str(j["error"].get("message", ""))
            g, why = grade.grade(ans, it["esperado"])
            res["results"].append({"benchmark": b["benchmark"], "id": it["id"], "ficheiro": it["ficheiro"], "http": r.status_code,
                                   "plan": j.get("plan"), "file": j.get("file"), "grade": g, "why": why, "ms": ms, "answer": ans,
                                   "limitations": j.get("limitations", [])})
            OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
            D.log("%s %s %-22s http=%d %-7s %6dms %s" % (b["benchmark"], it["id"], it["ficheiro"], r.status_code, g, ms, j.get("plan")))
            time.sleep(6.5)
        sc = sum(1 if r["grade"] == "OK" else .5 if r["grade"] == "PARCIAL" else 0 for r in res["results"])
        D.log("RESUMO AC-FILE-01: %.1f/%d = %.0f %%" % (sc, len(res["results"]), 100 * sc / len(res["results"])))
        D.log("FIM")
    finally:
        art.stop(procs)


if __name__ == "__main__":
    main()
