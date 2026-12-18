#!/bin/bash
# Corre NA GPU (root). Instala a AMALIA-9B ao lado (não toca na aurora-4b nem no gateway) e compara-a com a aurora-4b-r3.
exec > /root/amalia.log 2>&1
set -u; export HOME=/root; D=$(cd "$(dirname "$0")" && pwd)
AMALIA=${AMALIA:-hf.co/teex-pt/AMALIA-9B-0626-DPO-GGUF:Q4_K_M}
echo "== 1. a descarregar $AMALIA (~5,6 GB)"; ollama pull "$AMALIA" || { echo "ESTADO=ERRO_DOWNLOAD"; exit 1; }
ollama cp "$AMALIA" amalia-9b
CTRL=$(ollama list | awk '{print $1}' | grep -m1 -E '^aurora-4b-r3' || ollama list | awk '{print $1}' | grep -m1 -E '^aurora-4b')
JUIZ=${JUIZ:-$(ollama list | awk '{print $1}' | grep -m1 -iE '^qwen4' || ollama list | awk '{print $1}' | grep -m1 -E '^qwen3:30b')}
echo "== 2. controlo=$CTRL juiz=$JUIZ"
python3 "$D/comparar.py" amalia-9b "$CTRL" "$JUIZ" /root/amalia_resultado.json
curl -s http://127.0.0.1:11434/api/generate -d '{"model":"amalia-9b","keep_alive":0}' >/dev/null
echo "== produção intacta:"; ollama list | grep -E '^aurora-4b'; echo ESTADO=PRONTO
