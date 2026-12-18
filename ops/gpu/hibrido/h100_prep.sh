#!/bin/bash
# Depois da mudança para a H100: contexto fixo no Ollama (sem isto a aurora-4b ocupava os 80 GB), treino das 02:00 de novo, diagnóstico do som.
exec > /root/h100_prep.log 2>&1
touch /var/lib/aurora/data/usage/instalacao.jsonl
cp /root/h100/ronda3.sh /root/treino_factual/ronda3.sh
echo "== 1. Ollama: contexto 16k por omissão, até 4 modelos carregados"
mkdir -p /etc/systemd/system/ollama.service.d
cat > /etc/systemd/system/ollama.service.d/aurora.conf <<C
[Service]
Environment=OLLAMA_CONTEXT_LENGTH=16384
Environment=OLLAMA_MAX_LOADED_MODELS=4
Environment=OLLAMA_NUM_PARALLEL=2
C
M=/root/aurora_lora/gguf/Modelfile.v2; grep -q "num_ctx" $M || echo "PARAMETER num_ctx 8192" >> $M
systemctl daemon-reload; systemctl restart ollama; sleep 5
ollama create aurora-4b -f $M 2>&1 | tail -1
curl -s -m 180 http://127.0.0.1:11434/api/generate -d '{"model":"aurora-4b","prompt":"ok","keep_alive":-1,"options":{"num_predict":1}}' >/dev/null
ollama ps; nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader
echo "== 2. treino às 02:00 de Paris (o agendamento anterior perdeu-se com o reinício)"
systemctl stop aurora-ronda3.timer aurora-manter.service 2>/dev/null; systemctl reset-failed aurora-ronda3.timer aurora-ronda3.service aurora-manter.service 2>/dev/null
systemd-run --unit=aurora-ronda3 --on-calendar="2026-12-10 01:00:00 UTC" /bin/bash -c "cp /root/treino_factual.log /root/treino_factual_4.log; exec /bin/bash /root/treino_factual/ronda3.sh"
systemd-run --unit=aurora-manter /bin/bash -c 'FIM=$(date -d "2026-12-10 01:05:00 UTC" +%s); while [ $(date +%s) -lt $FIM ]; do touch /var/lib/aurora/data/usage/instalacao.jsonl; sleep 120; done'
systemctl list-timers aurora-ronda3.timer --no-pager | sed -n 2p; ls /root/aurora_f2
echo "== 3. som: MMAudio num vídeo existente"
V=$(ls -t /var/lib/aurora-video/*.mp4 | head -1); echo "vídeo: $V"
cd /opt/aurora-audio/MMAudio && timeout 600 /opt/aurora-audio/venv/bin/python demo.py --video "$V" --prompt "dog whining" --duration 5 --output /tmp/som_teste 2>&1 | tail -30
ls -la /tmp/som_teste 2>/dev/null
echo ESTADO=PRONTO
