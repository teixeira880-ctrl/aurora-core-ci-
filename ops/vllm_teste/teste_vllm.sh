#!/bin/bash
# vLLM vs Ollama (teste curto, 25 % da GPU, porta 8799, desligado no fim). Corre em segundo plano: log /root/vllm_teste.log
cat > /root/vllm_correr.sh <<'EOS'
export PIP_CACHE_DIR=/scratch/pipcache TMPDIR=/scratch/tmp HF_HOME=/scratch/hf
V=/scratch/vllm_venv
[ -x $V/bin/vllm ] || { python3 -m venv $V && $V/bin/pip install -q --upgrade pip && $V/bin/pip install -q vllm 2>&1 | tail -2; }
$V/bin/python -c "import vllm; print('vllm', vllm.__version__)"
M=Qwen/Qwen3-4B-Instruct-2507; O=qwen3:4b-instruct-2507-q4_K_M
$V/bin/vllm serve $M --host 127.0.0.1 --port 8799 --gpu-memory-utilization 0.25 --max-model-len 8192 --served-model-name q4b > /scratch/tmp/vllm_srv.log 2>&1 &
P=$!; for i in $(seq 1 120); do curl -s 127.0.0.1:8799/v1/models >/dev/null && break; sleep 5; done
curl -s 127.0.0.1:8799/v1/models >/dev/null || { echo "vLLM não arrancou"; tail -20 /scratch/tmp/vllm_srv.log; kill $P; exit 1; }
nvidia-smi --query-gpu=memory.used --format=csv,noheader
python3 /root/bench.py vllm q4b
kill $P; sleep 5; pkill -f "vllm serve" ; echo "vLLM desligado"
curl -s 127.0.0.1:11434/api/generate -d "{\"model\":\"$O\",\"prompt\":\"ok\",\"options\":{\"num_predict\":1}}" >/dev/null
python3 /root/bench.py ollama $O
curl -s 127.0.0.1:11434/api/generate -d "{\"model\":\"$O\",\"keep_alive\":0}" >/dev/null
echo FIM_VLLM $(date +%H:%M)
EOS
nohup bash /root/vllm_correr.sh > /root/vllm_teste.log 2>&1 &
sleep 2; echo "lançado $!"
