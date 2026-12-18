#!/bin/bash
# Contexto do Ollama 65 536 → 98 304 por pedido (com 3 em paralelo), para os 240 000 caracteres do conector (~66k tokens + 8k de resposta).
# Reverte se a memória passar 76 GB, a regressão não der 24/24 ou o pedido grande falhar/truncar.
set -u
F=/etc/systemd/system/ollama.service.d/zz-contexto.conf; PY=/opt/aurora/venv/bin/python
carregar(){ for m in qwen4:latest aurora-4b:latest; do curl -s -m 300 http://127.0.0.1:11434/api/generate -d "{\"model\":\"$m\",\"keep_alive\":-1}" >/dev/null; done; }
printf "[Service]\nEnvironment=OLLAMA_CONTEXT_LENGTH=98304\n" > $F
systemctl daemon-reload; systemctl restart ollama; sleep 8; carregar
MEM=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | head -1); echo "memória $MEM MiB"; ollama ps
$PY -W ignore - <<'P' > /root/ctx_grande.out 2>&1
import json, time, sys, os, urllib.request
sys.path.insert(0, "/opt/aurora/core/aurora_unified")
for l in open("/etc/aurora/aurora.env"):
    if "=" in l and not l.startswith("#"): k, v = l.strip().split("=", 1); os.environ.setdefault(k, v.strip('"'))
import keystore, config
B = json.load(open("/root/banco_120.json")); tools = B["tools"]
regras = ("Regra do ConstruPilot: os cálculos são feitos pelos motores; a IA lê, escolhe a ferramenta e explica. " * 400)[:40000]
k, kid = keystore.create(label="teste-ctx-temp", scopes=[s for s in config.SCOPES if s in ("chat", "inference", "models")], rate_chat=30)
try:
    corpo = {"model": "aurora-pro", "messages": [{"role": "system", "content": regras}, {"role": "user", "content": "Procura o cliente Dupont."}], "tools": tools, "max_tokens": 8000}
    print("caracteres do pedido:", len(json.dumps(corpo, ensure_ascii=False)))
    t = time.time()
    r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8790/v1/chat/completions", json.dumps(corpo).encode(), {"Content-Type": "application/json", "Authorization": "Bearer " + k}), timeout=600))
    m = r["choices"][0]["message"]; print("OK %.1fs tokens=%s ferramenta=%s" % (time.time() - t, r["usage"]["prompt_tokens"], [c["function"]["name"] for c in m.get("tool_calls") or []]))
except Exception as e: print("FALHOU", str(e)[:200])
finally: keystore.revoke(kid)
P
cat /root/ctx_grande.out
TR=$(journalctl -u ollama --since "-3 min" --no-pager | grep -oE "truncated = [1-9]" | head -1); echo "truncado: ${TR:-não}"
bash /root/reg_check4.sh > /root/reg_ctx.txt 2>&1; R=$(grep -oE "[0-9]+/[0-9]+" /root/reg_ctx.txt | tail -1); echo "regressão: $R"
if [ "$MEM" -gt 76000 ] || [ "$R" != "24/24" ] || ! grep -q "^OK.*find_clients" /root/ctx_grande.out || [ -n "$TR" ]; then
  rm -f $F; systemctl daemon-reload; systemctl restart ollama; sleep 8; carregar; echo "REVERTIDO"; else echo "CONTEXTO_98K_OK"; fi
echo FIM_CTX
