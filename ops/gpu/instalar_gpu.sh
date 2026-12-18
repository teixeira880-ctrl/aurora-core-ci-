#!/usr/bin/env bash
# Prepara uma máquina com GPU NVIDIA (Ubuntu com drivers, ex.: Scaleway «Ubuntu Jammy GPU OS») para servir os modelos da Aurora.
# O Ollama fica a ouvir só em 127.0.0.1: o PC chega lá por túnel SSH, nada fica exposto na Internet.
set -euo pipefail
exec > >(tee -a /root/aurora_gpu.log) 2>&1
echo "== $(date -u +%FT%TZ) GPU"; nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv
if ! command -v ollama >/dev/null; then
  curl -fsSL https://ollama.com/install.sh | sh
fi
mkdir -p /etc/systemd/system/ollama.service.d
cat > /etc/systemd/system/ollama.service.d/aurora.conf <<'CONF'
[Service]
Environment="OLLAMA_HOST=127.0.0.1:11434"
Environment="OLLAMA_KEEP_ALIVE=30m"
Environment="OLLAMA_NUM_PARALLEL=2"
CONF
systemctl daemon-reload; systemctl enable --now ollama; systemctl restart ollama; sleep 3
# Cérebro candidato: Qwen3.8-27B (Apache-2.0, texto + imagem). Com 40 GB ou mais de VRAM usa-se a versão Q8 (~30 GB, melhor
# qualidade); abaixo disso a Q4_K_M (~18 GB). Os modelos anteriores ficam instalados como recurso.
VRAM_MB=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | head -1 | tr -d ' ')
if [ "${VRAM_MB:-0}" -ge 40000 ]; then CEREBRO=qwen3.8:27b-q8_0; else CEREBRO=qwen3.8:27b; fi
echo "== VRAM ${VRAM_MB} MB -> cérebro $CEREBRO"; echo "$CEREBRO" > /root/aurora_cerebro.txt
for m in qwen3:4b-instruct-2507-q4_K_M granite3.3:2b qwen3:30b-a3b-instruct-2507-q4_K_M bge-m3 "$CEREBRO"; do
  echo "== pull $m"; ollama pull "$m"
done
echo "== modelos"; ollama list
for m in qwen3:30b-a3b-instruct-2507-q4_K_M "$CEREBRO"; do
  echo "== teste de velocidade ($m)"
  curl -s http://127.0.0.1:11434/api/generate -d "{\"model\":\"$m\",\"prompt\":\"Explica em 3 frases o que é uma laje aligeirada.\",\"stream\":false}" \
   | python3 -c 'import json,sys; r=json.load(sys.stdin); print("tokens/s = %.1f" % (r["eval_count"]/r["eval_duration"]*1e9)); print(r["response"][:300])'
done
echo "== PRONTO"
