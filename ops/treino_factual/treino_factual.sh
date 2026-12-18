#!/bin/bash
# Ciclo de aprendizagem factual (ronda 2): pares → exame de base → mistura → LoRA → aurora-4b-f2 → exame depois.
# Tudo pesado em /scratch; resultados pequenos copiados para /root/aurora_f2. Produção continua com aurora-4b.
exec > /root/treino_factual.log 2>&1
set -o pipefail
W=/scratch/aurora_f2; R=/root/aurora_f2; G=qwen3:30b-a3b-instruct-2507-q4_K_M; B=qwen3:4b-instruct-2507-q4_K_M
mkdir -p $W $R; cp /root/treino_factual/*.py /root/treino_factual/knowledge.jsonl $W/; cd $W
( while true; do touch /var/lib/aurora/data/usage/instalacao.jsonl; sleep 120; done ) & VIVO=$!
trap "kill $VIVO" EXIT
f(){ echo "== $(date -u +%T) $*"; }
f "1. pares factuais e exame (modelo $G)"
[ -f /root/aurora_sft/train.jsonl ] || { echo "ERRO: falta /root/aurora_sft/train.jsonl"; echo ESTADO=ERRO; exit 1; }
python3 gerar_pares.py knowledge.jsonl $W $G || { echo ESTADO=ERRO; exit 1; }
curl -s http://127.0.0.1:11434/api/generate -d "{\"model\":\"$G\",\"keep_alive\":0}" >/dev/null
cp pares.jsonl exame.jsonl controlo.json $R/
f "2. exame ANTES (sem base de conhecimento)"
python3 avaliar_factos.py exame.jsonl $B aurora-4b | tee $R/exame_antes.txt
f "3. mistura"
python3 construir_mix.py pares.jsonl /root/aurora_sft/train.jsonl $W/sft
f "4. treino LoRA (r=64, alpha=128, lr=1e-4, 3 épocas)"
curl -s -m 10 -X POST http://127.0.0.1:8794/libertar >/dev/null; nvidia-smi --query-gpu=memory.used --format=csv,noheader
/root/venv/bin/python /root/train_aurora_lora.py --data $W/sft --out $W/lora --max-samples 0 --epochs 3 --lr 1e-4 --rank 64 \
   --max-len 1024 --batch 4 --accum 4 || { echo ESTADO=ERRO; exit 1; }
cp $W/lora/resumo.json $R/
f "5. aurora-4b-f2 no Ollama (modelo de conversa do Qwen base)"
Q=$(ls $W/lora/gguf/*q4_K_M.gguf | head -1); [ -f "$Q" ] || { echo "ERRO: sem GGUF"; echo ESTADO=ERRO; exit 1; }
ollama show $B --modelfile | grep -v '^#' | sed "s#^FROM .*#FROM $Q#" > $W/Modelfile.f2
ollama create aurora-4b-f2 -f $W/Modelfile.f2 2>&1 | tail -1
f "6. exame DEPOIS"
python3 avaliar_factos.py exame.jsonl aurora-4b-f2 | tee $R/exame_depois.txt
cp resultado_*.json $R/ 2>/dev/null
f "FIM"; grep -h "^== " $R/exame_antes.txt $R/exame_depois.txt
df -h / /scratch | tail -2
echo ESTADO=PRONTO
