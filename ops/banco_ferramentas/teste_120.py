"""Banco de ferramentas: 120 ferramentas reais do ConstruPilot (~200k caracteres) num só pedido, 24 pedidos PT/FR/ES.
Mede: ferramenta certa, argumentos JSON válidos (com os obrigatórios), tokens do pedido, tempo."""
import json, time, sys, os, urllib.request
sys.path.insert(0, "/opt/aurora/core/aurora_unified")
for l in open("/etc/aurora/aurora.env"):
    if "=" in l and not l.startswith("#"): k, v = l.strip().split("=", 1); os.environ.setdefault(k, v.strip('"'))
import keystore, config
B = json.load(open("/root/banco_120.json")); tools = B["tools"]; req = {t["function"]["name"]: (t["function"]["parameters"] or {}).get("required", []) for t in tools}
SISTEMA = ("És o assistente do ConstruPilot, plataforma de construção. Regra: os cálculos, medições, quantidades e preços são feitos pelos MOTORES "
           "(ferramentas); tu lês o pedido, escolhes a ferramenta certa e explicas. Nunca calculas de cabeça nem inventas valores. "
           "Responde na língua do utilizador. Se faltar um dado obrigatório que não consegues obter com uma ferramenta, pergunta.")
modelo = sys.argv[1] if len(sys.argv) > 1 else "aurora-pro"
esc = [s for s in config.SCOPES if s in ("chat", "inference", "models")] or list(config.SCOPES)
k, kid = keystore.create(label="teste-120-temp", scopes=esc, rate_chat=60)
res = {"certos": 0, "args_ok": 0, "erros": 0, "n": 0}; tempos = []
try:
    for pedido, certos in B["casos"]:
        corpo = {"model": modelo, "messages": [{"role": "system", "content": SISTEMA}, {"role": "user", "content": pedido}], "tools": tools, "tool_choice": "auto", "max_tokens": 1200, "temperature": 0.1}
        t = time.time(); res["n"] += 1
        try:
            r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8790/v1/chat/completions", json.dumps(corpo).encode(),
                            {"Content-Type": "application/json", "Authorization": "Bearer " + k}), timeout=600))
        except urllib.error.HTTPError as e:
            res["erros"] += 1; print("ERRO HTTP %s %s | %s" % (e.code, e.read()[:200], pedido[:50])); continue
        except Exception as e:
            res["erros"] += 1; print("ERRO %s | %s" % (str(e)[:120], pedido[:50])); continue
        s = time.time() - t; tempos.append(s)
        m = r["choices"][0]["message"]; ch = m.get("tool_calls") or []
        nome = ch[0]["function"]["name"] if ch else None
        try: a = json.loads(ch[0]["function"]["arguments"]) if ch else None
        except Exception: a = None
        ok = nome in certos; aok = ok and isinstance(a, dict) and all(x in a for x in req.get(nome, []))
        res["certos"] += ok; res["args_ok"] += aok
        print("%s %s %5.1fs tok=%s %-28s args=%s | %s" % ("OK " if ok else "ERR", "A" if aok else "-", s, (r.get("usage") or {}).get("prompt_tokens"), nome, json.dumps(a, ensure_ascii=False)[:90] if a else (m.get("content") or "")[:80].replace("\n", " "), pedido[:50]))
finally:
    keystore.revoke(kid)
tempos.sort()
print("RESUMO %s: ferramenta certa %d/%d, argumentos válidos %d/%d, erros %d, tempo mediana %.1fs máx %.1fs" % (modelo, res["certos"], res["n"], res["args_ok"], res["n"], res["erros"], tempos[len(tempos)//2] if tempos else 0, tempos[-1] if tempos else 0))
