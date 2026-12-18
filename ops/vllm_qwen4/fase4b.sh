#!/bin/bash
D=/scratch/vllm_qwen4; exec > $D/fase4b.log 2>&1
echo "== $(date -u +%T) início (limite de 16 imagens)"
while pgrep -f fase4.sh >/dev/null; do sleep 10; done
docker rm -f aurora-qwen4-ensaio >/dev/null 2>&1
curl -s http://127.0.0.1:11434/api/generate -d '{"model":"aurora-4b","keep_alive":0}' >/dev/null; sleep 5
docker run -d --init --name aurora-qwen4-ensaio --gpus all --ipc=host --network host \
  -v $D/modelo:/modelo:ro -e HF_HUB_OFFLINE=1 -e VLLM_NO_USAGE_STATS=1 \
  vllm/vllm-openai:qwen4 /modelo --served-model-name qwen4:latest --host 127.0.0.1 --port 8802 \
  --trust-remote-code --enable-prefix-caching --engram-config.cpu_offload true \
  --gpu-memory-utilization 0.355 --max-model-len 98304 --max-num-seqs 16 --kv-cache-dtype fp8 \
  --enable-auto-tool-choice --tool-call-parser qwen4 --reasoning-parser qwen4 \
  --limit-mm-per-prompt '{"image":16,"video":0}' >/dev/null
for i in $(seq 1 90); do curl -sf http://127.0.0.1:8802/health >/dev/null && break; sleep 10; done
curl -sf http://127.0.0.1:8802/health >/dev/null || { echo FALHOU_ARRANQUE; docker logs aurora-qwen4-ensaio 2>&1 | tail -30; }
PONTE_SEM_RESERVA=1 nohup python3 /root/ponte_vllm.py > $D/ponte.log 2>&1 & PP=$!; sleep 2
cd /opt/aurora/core/aurora_unified
echo "== $(date -u +%T) vLLM plantas"; /opt/aurora/venv/bin/python /root/comparar.py http://127.0.0.1:11437 vllm_plantas so_plantas 2>&1
curl -s http://127.0.0.1:11437/ponte/estado; echo
kill $PP
docker stop -t 60 aurora-qwen4-ensaio >/dev/null; for i in $(seq 1 30); do docker ps -q -f name=aurora-qwen4-ensaio | grep -q . || break; sleep 5; done; docker rm -f aurora-qwen4-ensaio >/dev/null; sleep 10
curl -s http://127.0.0.1:11434/api/generate -d '{"model":"aurora-4b","prompt":"ok","stream":false,"keep_alive":-1,"options":{"num_predict":1}}' >/dev/null
curl -s http://127.0.0.1:11434/api/ps | python3 -c 'import json,sys;[print("ollama",m["name"],round(m.get("size_vram",0)/1e9,1),"GB VRAM de",round(m.get("size",0)/1e9,1)) for m in json.load(sys.stdin)["models"]]'
nvidia-smi --query-gpu=memory.used --format=csv,noheader; echo "== $(date -u +%T) FIM"
