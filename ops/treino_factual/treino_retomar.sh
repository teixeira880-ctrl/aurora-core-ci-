#!/bin/bash
# Retoma o ciclo factual a partir do treino (pares, exame «antes» e mistura já feitos em /scratch/aurora_f2).
# Antes do treino tira TODOS os modelos do Ollama e o de vídeo da GPU (a 1.ª tentativa falhou sem memória).
exec > /root/treino_factual.log 2>&1
W=/scratch/aurora_f2; R=/root/aurora_f2; B=qwen3:4b-instruct-2507-q4_K_M; cd $W || exit 1
( while true; do touch /var/lib/aurora/data/usage/instalacao.jsonl; sleep 120; done ) & VIVO=$!
trap "kill $VIVO" EXIT
f(){ echo "== $(date -u +%T) $*"; }
f "4. treino LoRA (r=64, alpha=128, lr=1e-4, 3 épocas) — retomado"
for m in $(curl -s http://127.0.0.1:11434/api/ps | python3 -c 'import json,sys; print(" ".join(x["name"] for x in json.load(sys.stdin).get("models",[])))'); do
  curl -s http://127.0.0.1:11434/api/generate -d "{\"model\":\"$m\",\"keep_alive\":0}" >/dev/null; echo "libertado $m"; done
curl -s -m 10 -X POST http://127.0.0.1:8794/libertar; echo; sleep 3
nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
/root/venv/bin/python /root/train_aurora_lora.py --data $W/sft --out $W/lora --max-samples 0 --epochs 3 --lr 1e-4 --rank 64 \
   --max-len 1024 --batch 2 --accum 8 || { echo ESTADO=ERRO; exit 1; }
cp $W/lora/resumo.json $R/
f "5. aurora-4b-f2 no Ollama (modelo de conversa do Qwen base)"
Q=$(ls $W/lora/gguf/*q4_K_M.gguf | head -1); [ -f "$Q" ] || { echo "ERRO: sem GGUF"; echo ESTADO=ERRO; exit 1; }
ollama show $B --modelfile | grep -v '^#' | sed "s#^FROM .*#FROM $Q#" > $W/Modelfile.f2
ollama create aurora-4b-f2 -f $W/Modelfile.f2 2>&1 | tail -1
curl -s -m 120 http://127.0.0.1:11434/api/generate -d '{"model":"aurora-4b","prompt":"ok","keep_alive":-1,"options":{"num_predict":1}}' >/dev/null   # produção de volta
f "6. exame DEPOIS"
python3 avaliar_factos.py exame.jsonl aurora-4b-f2 | tee $R/exame_depois.txt
cp resultado_*.json $R/ 2>/dev/null
f "FIM"; grep -h "^== " $R/exame_antes.txt $R/exame_depois.txt
echo ESTADO=PRONTO
