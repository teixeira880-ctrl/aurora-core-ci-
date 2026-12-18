#!/usr/bin/env bash
# Corre na GPU (enviado por TREINAR_GPU.cmd): dados → ensaio de 5 passos → treino completo → modelo aurora-27b no Ollama.
# Precisa de: INSTALAR_GPU.cmd já corrido (Ollama + qwen3.8:27b) e cerca de 200 GB livres em disco.
set -euo pipefail
D=/root/treino_aurora27b; OUT=/root/aurora27b; mkdir -p "$OUT"
exec > >(tee -a "$OUT/treino.log") 2>&1
echo "== $(date -u +%FT%TZ) início"; nvidia-smi --query-gpu=name,memory.total --format=csv; df -h /root | tail -1
cd "$D"
if [ ! -x .venv/bin/python ]; then python3 -m venv .venv; fi
.venv/bin/pip install -q --upgrade pip
.venv/bin/pip install -q torch "transformers>=5.27" "peft>=0.22" "trl>=1.20" datasets accelerate bitsandbytes
echo "== dados"
.venv/bin/python construir_dados.py --fontes fontes.json --saida dados --oasst2 "${OASST2:-10000}" --aya "${AYA:-4000}" --exames teste.jsonl validacao.jsonl
echo "== ensaio (5 passos)"
.venv/bin/python treinar.py --dados dados --saida "$OUT" --passos 5
echo "== treino completo"
.venv/bin/python treinar.py --dados dados --saida "$OUT"
echo "== exportar para o Ollama"
PY="$D/.venv/bin/python" bash exportar.sh "$OUT"
echo "== $(date -u +%FT%TZ) FIM"
