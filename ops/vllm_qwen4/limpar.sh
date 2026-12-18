#!/bin/bash
# Limpeza do ensaio: só o contentor aurora-qwen4-ensaio e os processos dele.
echo "== $(date -u +%T) estado"
docker ps -a --format '{{.Names}} {{.Status}}' | grep -i qwen4
nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader
CID=$(docker inspect -f '{{.Id}}' aurora-qwen4-ensaio 2>/dev/null)
if [ -n "$CID" ]; then
  PIDS=$(grep -l "$CID" /proc/[0-9]*/cgroup 2>/dev/null | cut -d/ -f3 | sort -u | tr '\n' ' ')
  echo "processos do contentor: $PIDS"; for p in $PIDS; do ps -o pid,stat,etime,comm -p $p --no-headers; done
  docker kill aurora-qwen4-ensaio 2>&1 | tail -1; sleep 5
  for p in $PIDS; do kill -9 $p 2>/dev/null; done; sleep 5
  docker rm -f aurora-qwen4-ensaio 2>&1 | tail -1
fi
sleep 5; docker ps -a --format '{{.Names}} {{.Status}}' | grep -i qwen4 || echo "contentor removido"
nvidia-smi --query-gpu=memory.used --format=csv,noheader
nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader
echo "== aurora-4b no Ollama"; timeout 120 curl -s http://127.0.0.1:11434/api/generate -d '{"model":"aurora-4b","prompt":"ok","keep_alive":-1,"options":{"num_predict":1}}' | head -c 120; echo
curl -s http://127.0.0.1:11434/api/ps | python3 -c 'import json,sys;[print("ollama",m["name"],round(m.get("size_vram",0)/1e9,1),"GB VRAM de",round(m.get("size",0)/1e9,1)) for m in json.load(sys.stdin)["models"]]'
ps aux | grep -E "fase3.sh|vllm_testes" | grep -v grep | awk '{print $2, $11, $12, $13}'
echo "== regressão"; timeout 900 bash /root/reg_check4.sh 2>&1 | tail -4
echo FIM_LIMPEZA
