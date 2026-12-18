#!/bin/bash
# Fase 3: ensaio do qwen4 no vLLM (Docker) ao lado da produção, porta 8802 (só localhost). Não muda o router nem o Ollama qwen4.
D=/scratch/vllm_qwen4; L=$D/fase3.log; exec > $L 2>&1
echo "== $(date -u +%T) início"
until docker images | grep -q "vllm-openai.*qwen4"; do sleep 10; done; echo "imagem ok"
docker rm -f aurora-qwen4-ensaio >/dev/null 2>&1
# liberta a cópia da aurora-4b no Ollama (a produção usa a do vLLM 8799); volta a carregá-la no fim
curl -s http://127.0.0.1:11434/api/generate -d '{"model":"aurora-4b","keep_alive":0}' >/dev/null; sleep 5
nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader
docker run -d --init --name aurora-qwen4-ensaio --gpus all --ipc=host --network host \
  -v $D/modelo:/modelo:ro -e HF_HUB_OFFLINE=1 -e VLLM_NO_USAGE_STATS=1 \
  vllm/vllm-openai:qwen4 /modelo --served-model-name qwen4-vllm --host 127.0.0.1 --port 8802 \
  --trust-remote-code --enable-prefix-caching --engram-config.cpu_offload true \
  --gpu-memory-utilization 0.355 --max-model-len 32768 --max-num-seqs 16 --kv-cache-dtype fp8 \
  --enable-auto-tool-choice --tool-call-parser qwen4 --reasoning-parser qwen4 \
  --limit-mm-per-prompt '{"image":4,"video":0}'
for i in $(seq 1 90); do curl -sf http://127.0.0.1:8802/health >/dev/null && break; sleep 10; done
docker logs aurora-qwen4-ensaio 2>&1 | grep -iE "error|memory|KV cache|maximum concurrency|Loading|startup" | tail -15
curl -sf http://127.0.0.1:8802/health >/dev/null || { echo "FALHOU_ARRANQUE"; docker logs aurora-qwen4-ensaio 2>&1 | tail -40; docker rm -f aurora-qwen4-ensaio; curl -s http://127.0.0.1:11434/api/generate -d '{"model":"aurora-4b","prompt":"ok","keep_alive":-1,"options":{"num_predict":1}}' >/dev/null; echo FIM; exit 1; }
nvidia-smi --query-gpu=memory.used --format=csv,noheader
echo "== $(date -u +%T) testes"
/opt/aurora-vllm/venv/bin/python /root/vllm_testes.py
docker stop -t 60 aurora-qwen4-ensaio; for i in $(seq 1 30); do docker ps -q -f name=aurora-qwen4-ensaio | grep -q . || break; sleep 5; done; docker rm -f aurora-qwen4-ensaio; sleep 10
curl -s http://127.0.0.1:11434/api/generate -d '{"model":"aurora-4b","prompt":"ok","keep_alive":-1,"options":{"num_predict":1}}' >/dev/null
nvidia-smi --query-gpu=memory.used --format=csv,noheader; echo "== $(date -u +%T) FIM"
