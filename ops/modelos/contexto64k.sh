#!/bin/bash
# Aurora: contexto de 64k tokens (Ollama 65536 + cache KV q8 + flash attention; gateway aceita ~200 000 caracteres). Volta atrás se falhar.
T=$(date +%Y%m%d%H%M); E=/etc/aurora/aurora.env; O=/etc/systemd/system/ollama.service.d; mkdir -p $O
echo "== $(date) contexto 64k"
cp $E $E.antes_64k_$T; [ -f $O/aurora-contexto.conf ] && cp $O/aurora-contexto.conf /root/ollama-contexto.antes_$T
volta(){ cp $E.antes_64k_$T $E; rm -f $O/aurora-contexto.conf; systemctl daemon-reload; systemctl restart ollama; sleep 5; systemctl restart aurora-core aurora-gateway; echo "REVERTIDO: $1"; exit 1; }
grep -q '^MAX_CONTEXT_CHARS=' $E && sed -i 's/^MAX_CONTEXT_CHARS=.*/MAX_CONTEXT_CHARS=200000/' $E || echo 'MAX_CONTEXT_CHARS=200000' >> $E
cat > $O/aurora-contexto.conf <<'X'
[Service]
Environment="OLLAMA_CONTEXT_LENGTH=65536"
Environment="OLLAMA_FLASH_ATTENTION=1"
Environment="OLLAMA_KV_CACHE_TYPE=q8_0"
X
systemctl daemon-reload; systemctl restart ollama; sleep 6
systemctl restart aurora-core aurora-gateway; sleep 8
c=$(curl -s -o /dev/null -w '%{http_code}' -m 3 localhost:8790/health); echo "gateway HTTP $c"; [ "$c" = 200 ] || [ "$c" = 401 ] || volta "gateway"
nvidia-smi --query-gpu=memory.used,memory.free --format=csv,noheader
# teste: ~40 000 tokens com um dado escondido no início, pelo mesmo caminho do Core (Ollama /v1/chat/completions)
M=$(grep -oP '^CORE_PRO_MODEL=\K.*' $E)
python3 - "$M" <<'PY'
import json, sys, time, urllib.request
m = sys.argv[1]
frase = "A obra decorre em Braga e o betão é entregue pela central às oito da manhã, depois da verificação dos moldes. "
txt = "O código secreto da obra é LARANJA-4417. " + frase * 1500 + "\nPergunta: qual é o código secreto da obra? Responde só com o código."
b = json.dumps({"model": m, "messages": [{"role": "user", "content": txt}], "max_tokens": 20, "temperature": 0}).encode()
t = time.time()
r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/v1/chat/completions", b, {"Content-Type": "application/json"}), timeout=600))
u = r.get("usage", {}); a = r["choices"][0]["message"]["content"]
print("caracteres:", len(txt), "tokens_entrada:", u.get("prompt_tokens"), "tempo_s:", round(time.time() - t, 1), "resposta:", a.strip()[:60])
print("CONTEXTO_TESTE:", "PASSOU" if "4417" in a and (u.get("prompt_tokens") or 0) > 30000 else "FALHOU")
PY
ollama ps 2>/dev/null | head -5
nvidia-smi --query-gpu=memory.used,memory.free --format=csv,noheader
echo "== regressão"; R=$(bash /root/reg_check3.sh 2>&1 | grep -E "RESULTADO|FALHA"); echo "$R"
echo "$R" | grep -q "RESULTADO: 24/24" || volta "regressão"
echo "== $(date) FIM_64K"
