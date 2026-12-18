#!/bin/bash
# OLLAMA_NUM_PARALLEL 1 -> 2 (aprovado pelo utilizador 13/12/2026 19:23), com cópia e reversão automática se o Ollama não responder.
F=/etc/systemd/system/ollama.service.d/aurora.conf
cp $F $F.bak_par1
sed -i 's/OLLAMA_NUM_PARALLEL=1/OLLAMA_NUM_PARALLEL=2/' $F; grep NUM_PARALLEL $F
systemctl daemon-reload && systemctl restart ollama; sleep 8
t0=$(date +%s)
R=$(curl -s -m 300 http://127.0.0.1:11434/api/chat -d '{"model":"qwen4:latest","stream":false,"think":false,"messages":[{"role":"user","content":"Responde só: 2+2="}],"options":{"num_predict":20}}' | python3 -c 'import json,sys; print(json.load(sys.stdin)["message"]["content"].strip()[:40])' 2>&1)
echo "teste qwen4: [$R] em $(( $(date +%s) - t0 )) s"
if echo "$R" | grep -q 4; then echo OLLAMA_OK_PARALELO_2; else echo FALHOU_REVERTO; cp $F.bak_par1 $F; systemctl daemon-reload; systemctl restart ollama; sleep 5; echo revertido; fi
curl -s -m 10 -o /dev/null -w "gateway /v1/models %{http_code}\n" http://127.0.0.1:8790/v1/models
echo == rft; tail -1 /root/pro_rft.log; wc -l /scratch/aurora_pro_bruto/rft_c1*.jsonl
pgrep -f '^bash /root/pro_noite.sh$' >/dev/null && echo pro_noite_agendado
nvidia-smi --query-gpu=memory.used --format=csv,noheader
