"""Import validated AURORA CONSTRUCTION knowledge units into /v1/aurora/memory and prove persistence.

Only units whose estado_validacao starts with "VALIDADO" are written. Existing notes with the same name are
not overwritten unless --replace is given. The key and the address come from the environment and are never
written to disk or printed.

    AURORA_BASE=https://<endereço>/v1 AURORA_KEY=... python -B ops/construction/import_knowledge.py --dry-run
    AURORA_BASE=... AURORA_KEY=... python -B ops/construction/import_knowledge.py
    AURORA_BASE=... AURORA_KEY=... python -B ops/construction/import_knowledge.py --verify-only

--verify-only is the persistence test: it runs in a separate process (a new session), lists the notes and
asks /v1/aurora/run the reformulated questions, checking that the recalled note is used and that the answer
contains the validated reference. It sends one request at a time with timeouts and bounded retries.
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
UNITS = HERE / "knowledge_v1.jsonl"
# Reformulated questions (not the diagnostic wording) and the text the answer must contain.
PROBES = [
    ("ac-ku-0004", "Em Portugal, qual é o diploma base do licenciamento de obras, isto é, do regime jurídico da urbanização e edificação?", "555/99"),
    ("ac-ku-0001", "Num percurso acessível, que largura útil mínima devem ter os vãos de porta?", "0,77"),
    ("ac-ku-0002", "Quais são o regime jurídico e o regulamento técnico de segurança contra incêndio em edifícios?", "220/2008"),
]


def note_text(u):
    return ("%s [AURORA CONSTRUCTION | %s | %s | %s]\n%s: %s\nMétodo: %s\nFórmulas: %s\nLimitações: %s\n"
            "Fonte: %s (%s). Versão: %s. Estado: %s. Proposto em %s.") % (
        u["id"], u["especialidade"], u["subespecialidade"], u["jurisdicao"], u["conceito"], u["definicao"],
        u["metodo"], "; ".join(u["formulas"]) or "-", u["limitacoes"], u["fonte"], u["ligacao"], u["data_versao"],
        u["estado_validacao"], u["proposto_em"])


def client():
    base, key = os.environ.get("AURORA_BASE", "").rstrip("/"), os.environ.get("AURORA_KEY", "")
    if not base or not key:
        sys.exit("Defina AURORA_BASE (terminado em /v1) e AURORA_KEY no ambiente.")
    return base, httpx.Client(timeout=240, headers={"Authorization": "Bearer " + key})


def call(c, base, path, body):
    for attempt in range(3):
        try:
            r = c.post(base + path, json=body)
        except httpx.HTTPError as e:
            err = type(e).__name__
        else:
            if r.status_code not in (429, 502, 503, 504):
                return r
            err = r.status_code
        wait = 5 * (attempt + 1)
        print("  tentativa %d falhou (%s); nova tentativa em %ds" % (attempt + 1, err, wait))
        time.sleep(wait)
    sys.exit("Serviço indisponível: formação suspensa.")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--replace", action="store_true")
    ap.add_argument("--verify-only", action="store_true")
    a = ap.parse_args()
    units = [json.loads(l) for l in UNITS.read_text(encoding="utf-8").splitlines() if l.strip()]
    ok = [u for u in units if u["estado_validacao"].startswith("VALIDADO")]
    print("%d unidades no ficheiro, %d validadas" % (len(units), len(ok)))
    if a.dry_run:
        for u in ok: print("  %-12s %s" % (u["id"].lower(), u["conceito"]))
        return
    base, c = client()
    existing = set(call(c, base, "/aurora/memory", {"action": "list"}).json().get("notes", []))
    if not a.verify_only:
        for u in ok:
            name = u["id"].lower()
            if name in existing and not a.replace:
                print("  %s já existe: não substituído (use --replace com autorização)" % name); continue
            r = call(c, base, "/aurora/memory", {"action": "put", "name": name, "text": note_text(u)})
            print("  %s -> HTTP %d %s" % (name, r.status_code, r.text[:120]))
            time.sleep(1)
        print("Gravação terminada. Corra agora --verify-only num processo novo para o teste de persistência.")
        return
    print("Notas na memória:", sorted(existing))
    passed = 0
    for name, q, must in PROBES:
        rec = call(c, base, "/aurora/memory", {"action": "recall", "query": q}).json()
        got = [n["name"] for n in rec.get("notes", [])]
        r = call(c, base, "/aurora/run", {"input": q}).json()
        used = [n["name"] for n in r.get("memory_used", [])]
        ans = r.get("answer") or ""
        good = name in got and name in used and must in ans and r.get("validation", {}).get("references_grounded", False)
        passed += good
        print("\n[%s] %s\n  recall=%s memory_used=%s grounded=%s\n  resposta: %s" % (
            "PASSOU" if good else "FALHOU", q, got, used, r.get("validation", {}).get("references_grounded"), ans[:400]))
        time.sleep(2)
    print("\nPersistência: %d/%d" % (passed, len(PROBES)))
    sys.exit(0 if passed == len(PROBES) else 1)


if __name__ == "__main__":
    main()
