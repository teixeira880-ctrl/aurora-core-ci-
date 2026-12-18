"""Fase 0 — resumo do registo de pedidos: por motor, nº de pedidos, latência p50/p95, custo estimado, cascata, erros.
Uso: python3 painel.py [/var/lib/aurora/data/registo] [--dias 7]"""
import glob, json, os, sys, time


def _pct(v, p):
    if not v: return None
    v = sorted(v); k = max(0, min(len(v) - 1, int(round(p / 100 * (len(v) - 1))))); return v[k]


def resumo(pasta, dias=7):
    desde = time.time() - dias * 86400; por = {}
    for f in sorted(glob.glob(os.path.join(pasta, "*.jsonl"))):
        for l in open(f, encoding="utf-8"):
            try: d = json.loads(l)
            except ValueError: continue
            if d.get("t", 0) < desde: continue
            m = por.setdefault(d.get("motor") or "?", {"n": 0, "tempos": [], "custo": 0.0, "cascata": 0, "erros": 0, "nao_verificado": 0})
            m["n"] += 1; m["tempos"].append(d.get("tempo_s") or 0); m["custo"] += d.get("custo_eur_est") or 0
            m["cascata"] += bool(d.get("cascata")); m["erros"] += bool(d.get("erro")); m["nao_verificado"] += d.get("verificacao") == "nao_verificado"
    return {k: {"pedidos": v["n"], "p50_s": _pct(v["tempos"], 50), "p95_s": _pct(v["tempos"], 95), "custo_eur": round(v["custo"], 3),
                "cascata": v["cascata"], "erros": v["erros"], "nao_verificado": v["nao_verificado"]} for k, v in por.items()}


if __name__ == "__main__":
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    dias = int(sys.argv[sys.argv.index("--dias") + 1]) if "--dias" in sys.argv else 7
    print(json.dumps(resumo(a[0] if a else "/var/lib/aurora/data/registo", dias), ensure_ascii=False, indent=1))
