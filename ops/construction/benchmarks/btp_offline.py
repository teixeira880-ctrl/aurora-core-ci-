"""Avaliação RÁPIDA dos exames AC-BTP sem o PC (segundos em vez de horas).

Corre o router do modo BTP (btp_mode.decide) em todos os itens, com o histórico real das respostas anteriores.
Itens cuja resposta esperada é «conversa» e que o router entrega ao modelo contam como OK de encaminhamento;
o texto da conversa (modelo qwen3) só pode ser verificado no PC (btp_run.py).
Uso: python btp_offline.py [AC-BTP-01 ...]   (sem argumentos: todos os AC-BTP-*.json)
"""
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[2] / "aurora_unified")]
import btp_grade as G   # noqa: E402
import btp_mode as B    # noqa: E402


def run_item(it, decide=None):
    decide = decide or B.decide
    hist, c, txt = [], None, None
    for t in it.get("turnos") or [it["pergunta"]]:
        c, txt = decide(t, hist)
        hist += [{"role": "user", "content": t}, {"role": "assistant", "content": txt or "", "tool_calls": [c] if c else []}]
    if it["esperado"]["tool"] == "conversa" and not c: return "OK", "(conversa: texto só no PC)", "conversa"
    return G.grade({"tool_calls": [c] if c else [], "answer": txt or ""}, it["esperado"])


def main(names, decide=None, quiet=False):
    tot = ok = 0; falhas = []
    for name in names:
        b = json.loads((HERE / (name + ".json")).read_text(encoding="utf-8")); sc = 0
        for it in b["itens"]:
            g, why, tool = run_item(it, decide); sc += 1 if g == "OK" else .5 if g == "PARCIAL" else 0
            if g != "OK": falhas.append((name, it["id"], g, tool, why))
        tot += len(b["itens"]); ok += sc
        if not quiet: print("%-10s %5.1f/%-3d %3.0f %%" % (name, sc, len(b["itens"]), 100 * sc / len(b["itens"])))
    if not quiet:
        for f in falhas: print("  ", *f)
        print("TOTAL %.1f/%d = %.1f %%" % (ok, tot, 100 * ok / tot))
    return ok, tot, falhas


if __name__ == "__main__":
    names = sys.argv[1:] or sorted(p.stem for p in HERE.glob("AC-BTP-*.json"))
    main(names)
