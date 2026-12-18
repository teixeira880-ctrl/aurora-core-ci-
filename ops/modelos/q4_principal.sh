#!/bin/bash
# Qwen4 como cérebro (raciocínio) E modelo principal, a pedido do utilizador. Testes antes/depois; resultados no fim.
E=/etc/aurora/aurora.env; T=$(date +%Y%m%d%H%M); cp $E $E.antes_q4principal_$T
echo "== $(date) Qwen4 principal"
Q=$(ollama list | awk '/^qwen4/{print $1; exit}'); echo "modelo: $Q"; [ -n "$Q" ] || { echo "ERRO: qwen4 não está instalado"; exit 1; }
for v in CORE_PRO_MODEL AURORA_MODELO_PRINCIPAL CORE_THINK_MODEL; do grep -q "^$v=" $E && sed -i "s|^$v=.*|$v=$Q|" $E || echo "$v=$Q" >> $E; done
grep -E "^(CORE_PRO_MODEL|AURORA_MODELO_PRINCIPAL|CORE_THINK_MODEL|CORE_FAST_MODEL)=" $E
systemctl restart aurora-core aurora-gateway; sleep 8
echo "gateway HTTP $(curl -s -o /dev/null -w '%{http_code}' -m 3 localhost:8790/health)"
python3 - "$Q" <<'PY'
import json, sys, time, urllib.request, urllib.error
m = sys.argv[1]
frase = "A obra decorre em Braga e o betão é entregue pela central às oito da manhã, depois da verificação dos moldes. "
txt = "O código secreto da obra é LARANJA-4417. " + frase * 1500 + "\nPergunta: qual é o código secreto da obra? Responde só com o código."
b = json.dumps({"model": m, "messages": [{"role": "user", "content": txt}], "max_tokens": 400, "temperature": 0}).encode()
t = time.time()
try:
    r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/v1/chat/completions", b, {"Content-Type": "application/json"}), timeout=600))
    u = r.get("usage", {}); a = r["choices"][0]["message"]["content"]
    print("contexto: tokens_entrada", u.get("prompt_tokens"), "tempo_s", round(time.time() - t, 1), "resposta", a.strip()[-60:])
    print("CONTEXTO_Q4:", "PASSOU" if "4417" in a else "FALHOU")
except urllib.error.HTTPError as e: print("CONTEXTO_Q4: ERRO", e.code, e.read()[:200])
PY
ollama ps | head -5; nvidia-smi --query-gpu=memory.used,memory.free --format=csv,noheader
echo "== regressão"; bash /root/reg_check3.sh 2>&1 | grep -E "RESULTADO|FALHA"
echo "== $(date) FIM_Q4P"
