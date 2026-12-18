#!/bin/bash
echo "== ficheiros que mexem no contexto do ollama"
grep -rln "OLLAMA_CONTEXT_LENGTH" /etc/systemd/system/ollama.service* /etc/systemd/system/ollama.service.d 2>/dev/null
for f in $(grep -rln "OLLAMA_CONTEXT_LENGTH" /etc/systemd/system/ollama.service.d /etc/systemd/system/ollama.service 2>/dev/null); do cp $f /root/$(basename $f).antes_64k; sed -i 's/OLLAMA_CONTEXT_LENGTH=[0-9]*/OLLAMA_CONTEXT_LENGTH=65536/' $f; done
systemctl daemon-reload; systemctl restart ollama; sleep 6; systemctl show ollama -p Environment | tr ' ' '\n' | grep CONTEXT
systemctl restart aurora-core aurora-gateway; sleep 6
M=$(grep -oP '^CORE_PRO_MODEL=\K.*' /etc/aurora/aurora.env)
python3 - "$M" <<'PY'
import json, sys, time, urllib.request, urllib.error
m = sys.argv[1]
frase = "A obra decorre em Braga e o betão é entregue pela central às oito da manhã, depois da verificação dos moldes. "
txt = "O código secreto da obra é LARANJA-4417. " + frase * 1500 + "\nPergunta: qual é o código secreto da obra? Responde só com o código."
b = json.dumps({"model": m, "messages": [{"role": "user", "content": txt}], "max_tokens": 20, "temperature": 0}).encode()
t = time.time()
try:
    r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/v1/chat/completions", b, {"Content-Type": "application/json"}), timeout=600))
except urllib.error.HTTPError as e:
    print("ERRO", e.code, e.read()[:300]); sys.exit()
u = r.get("usage", {}); a = r["choices"][0]["message"]["content"]
print("tokens_entrada:", u.get("prompt_tokens"), "tempo_s:", round(time.time() - t, 1), "resposta:", a.strip()[:60])
print("CONTEXTO_TESTE:", "PASSOU" if "4417" in a and (u.get("prompt_tokens") or 0) > 30000 else "FALHOU")
PY
ollama ps | head -4; nvidia-smi --query-gpu=memory.used,memory.free --format=csv,noheader
echo "== regressão"; bash /root/reg_check3.sh 2>&1 | grep -E "RESULTADO|FALHA"
echo "== piper val_mos"; grep -rn "val_mos\|ModelCheckpoint" /scratch/aurora-voz-treino/src/piper/train/*.py 2>/dev/null | head -8
