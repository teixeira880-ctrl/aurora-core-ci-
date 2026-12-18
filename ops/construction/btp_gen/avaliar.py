"""Avalia um router (decide) nos conjuntos gerados: exatidão da ferramenta e resultado completo (btp_grade)."""
import json, sys
from collections import Counter, defaultdict
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "benchmarks"), str(HERE.parents[2] / "aurora_unified")]
import btp_grade as G   # noqa: E402


def avaliar(decide, ficheiro, mostrar=0):
    rows = [json.loads(l) for l in open(HERE / ficheiro, encoding="utf-8")]
    ok_tool = ok_full = 0; por = defaultdict(Counter); falhas = []
    for x in rows:
        c, txt = decide(x["turnos"][0], [])
        tool = c["name"] if c else "conversa"
        good_tool = tool == x["esperado"]["tool"]
        g = G.grade({"tool_calls": [c] if c else [], "answer": txt or "(conversa)"}, {k: v for k, v in x["esperado"].items()})[0] if good_tool else "FALHA"
        ok_tool += good_tool; ok_full += g == "OK"
        por[x["intencao"]]["n"] += 1; por[x["intencao"]]["ok"] += g == "OK"
        if g != "OK": falhas.append((x["modelo"], x["esperado"]["tool"], tool, x["turnos"][0]))
    n = len(rows)
    print("%s: ferramenta %.1f %% · completo %.1f %% (n=%d)" % (ficheiro, 100 * ok_tool / n, 100 * ok_full / n, n))
    for k, v in sorted(por.items()): print("   %-26s %5.1f %%" % (k, 100 * v["ok"] / v["n"]))
    for f in Counter((m, e, t) for m, e, t, _ in falhas).most_common(mostrar): print("   falha", f)
    return ok_tool / n, ok_full / n, falhas


if __name__ == "__main__":
    import btp_mode as B
    for f in sys.argv[1:] or ["teste.jsonl"]: avaliar(B.decide, f, 12)
