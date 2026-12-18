import json, os, sys, time
sys.path.insert(0, os.path.dirname(__file__))
import painel


def test_resumo(tmp_path):
    f = tmp_path / "x.jsonl"
    f.write_text("\n".join(json.dumps({"t": time.time(), "motor": "aurora-pro", "tempo_s": t, "custo_eur_est": 0.001}) for t in [1, 2, 3, 10]) + "\nlixo\n")
    r = painel.resumo(str(tmp_path))["aurora-pro"]
    assert r["pedidos"] == 4 and r["p95_s"] == 10 and abs(r["custo_eur"] - 0.004) < 1e-9
