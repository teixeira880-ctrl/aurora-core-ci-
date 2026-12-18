"""Mede o passo «parse» (escolher o motor e copiar os parâmetros) num modelo do Ollama, no teste fixo dos motores.
Uso: python avaliar_parse.py motores_teste.jsonl MODELO [saida.json]"""
import json, sys, urllib.request
from motores_professor import SISTEMA_PARSE

def _igual(a, b):
    if isinstance(b, (int, float)) and not isinstance(b, bool):
        try: return abs(float(a) - float(b)) <= 1e-6 * max(1.0, abs(float(b)))
        except (TypeError, ValueError): return False
    if isinstance(b, list):
        if isinstance(a, (int, float)) and len(set(b)) == 1: return _igual(a, b[0])   # «7 kN/m» em todos os vãos
        return isinstance(a, list) and len(a) == len(b) and all(_igual(x, y) for x, y in zip(a, b))
    return str(a).strip().lower() == str(b).strip().lower()

def avaliar(teste, modelo):
    casos = [json.loads(l) for l in open(teste, encoding="utf-8") if l.strip()]; ok_motor = ok_tudo = 0; falhas = []
    for c in casos:
        body = {"model": modelo, "stream": False, "format": "json", "options": {"temperature": 0, "num_predict": 300},
                "messages": [{"role": "system", "content": SISTEMA_PARSE}, {"role": "user", "content": c["pedido"]}]}
        try:
            r = urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/api/chat", json.dumps(body).encode(),
                                                              {"Content-Type": "application/json"}), timeout=180)
            o = json.loads(json.loads(r.read())["message"]["content"])
        except Exception as e: o = {"erro": str(e)[:80]}
        m = o.get("engine") == c["engine"]; prm = o.get("params") or {}
        t = m and isinstance(prm, dict) and all(_igual(prm.get(k), v) for k, v in c["params"].items())
        ok_motor += m; ok_tudo += t
        if not t and len(falhas) < 8: falhas.append({"pedido": c["pedido"], "esperado": {"engine": c["engine"], "params": c["params"]}, "obtido": o})
    return {"modelo": modelo, "n": len(casos), "motor_certo": ok_motor, "tudo_certo": ok_tudo, "falhas": falhas}

if __name__ == "__main__":
    res = avaliar(sys.argv[1], sys.argv[2])
    print("PARSE %s: motor certo %d/%d | motor+parâmetros certos %d/%d" % (res["modelo"], res["motor_certo"], res["n"], res["tudo_certo"], res["n"]))
    if len(sys.argv) > 3: json.dump(res, open(sys.argv[3], "w"), ensure_ascii=False, indent=1)
