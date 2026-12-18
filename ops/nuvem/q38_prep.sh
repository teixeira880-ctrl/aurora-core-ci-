#!/usr/bin/env bash
# Descarrega o Qwen3.8-27B (Ollama, Q4_K_M, ~18 GB) na GPU e mede a velocidade, sem tocar no modelo em produção.
set -uo pipefail
echo "== $(date -u +%FT%TZ) pull qwen3.8:27b"
ollama pull qwen3.8:27b || { echo "PULL FALHOU"; exit 1; }
ollama list
for M in qwen3:30b-a3b-instruct-2507-q4_K_M qwen3.8:27b; do
  echo "== velocidade $M"
  curl -s http://127.0.0.1:11434/api/generate -d "{\"model\":\"$M\",\"prompt\":\"Explica em 3 frases o que é uma laje aligeirada.\",\"stream\":false,\"think\":false}" \
   | python3 -c 'import json,sys; r=json.load(sys.stdin); print("tokens/s = %.1f" % (r["eval_count"]/r["eval_duration"]*1e9)); print(r.get("response","")[:400])'
done
nvidia-smi --query-gpu=memory.used,memory.total --format=csv
echo "== PREP OK"
