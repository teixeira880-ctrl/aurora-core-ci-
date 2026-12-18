#!/bin/bash
# Ronda 3: (1) diagnóstico de memorização da f2; (2) pares situacionais; (3) treino 6 épocas lr 2e-4; (4) exames.
exec > /root/treino_factual.log 2>&1
export HOME=${HOME:-/root}   # o ollama CLI falha sem HOME (systemd não o define)
W=/scratch/aurora_f2; R=/root/aurora_f2; G=qwen3:30b-a3b-instruct-2507-q4_K_M; B=qwen3:4b-instruct-2507-q4_K_M
mkdir -p $W; cp /root/treino_factual/*.py /root/treino_factual/knowledge.jsonl $W/; cd $W || exit 1
for f in pares.jsonl exame.jsonl controlo.json; do [ -f $W/$f ] || cp $R/$f $W/ || { echo "ERRO: falta $R/$f"; echo ESTADO=ERRO; exit 1; }; done
( while true; do touch /var/lib/aurora/data/usage/instalacao.jsonl; sleep 120; done ) & VIVO=$!
trap "kill $VIVO" EXIT
f(){ echo "== $(date -u +%T) $*"; }
livre(){ for m in $(curl -s http://127.0.0.1:11434/api/ps | python3 -c 'import json,sys; print(" ".join(x["name"] for x in json.load(sys.stdin).get("models",[])))'); do
  [ "$m" = "$1" ] || curl -s http://127.0.0.1:11434/api/generate -d "{\"model\":\"$m\",\"keep_alive\":0}" >/dev/null; done; }
f "1. memorização da f2 (perguntas do treino)"
python3 avaliar_memoria.py pares.jsonl knowledge.jsonl aurora-4b 80 | tee $R/memoria_4b.txt
livre none
f "2. pares situacionais ($G)"
python3 gerar_pares.py knowledge.jsonl $W $G --situacional --controlo=$W/controlo.json || { echo ESTADO=ERRO; exit 1; }
curl -s http://127.0.0.1:11434/api/generate -d "{\"model\":\"$G\",\"keep_alive\":0}" >/dev/null
cp pares_situacionais.jsonl $R/
f "3. mistura"
rm -rf $W/sft3; python3 construir_mix3.py pares.jsonl pares_situacionais.jsonl /root/aurora_sft/train.jsonl $W/sft3
f "4. treino LoRA (r=64, alpha=128, lr=2e-4, 6 épocas)"
livre none; curl -s -m 10 -X POST http://127.0.0.1:8794/libertar; echo; sleep 3
nvidia-smi --query-gpu=memory.used --format=csv,noheader
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
rm -rf $W/lora3
/root/venv/bin/python /root/train_aurora_lora.py --data $W/sft3 --out $W/lora3 --max-samples 0 --epochs 6 --lr 2e-4 --rank 64 \
   --max-len 1024 --batch 2 --accum 8 --no-gguf || { echo ESTADO=ERRO; exit 1; }
cp $W/lora3/resumo.json $R/resumo3.json
f "5. GGUF + aurora-4b-f3"
cd /root && /root/venv/bin/python - <<'PY' || { echo ESTADO=ERRO; exit 1; }
import sys, shutil
from pathlib import Path
sys.path.insert(0, "/root"); sys.argv = ["x"]
import train_aurora_lora as T
from huggingface_hub import snapshot_download
md = Path("/scratch/aurora_f2/lora3/merged")
import shutil as _sh; _sh.rmtree(md, ignore_errors=True)
sys.path.insert(0, "/root/treino_factual"); import merge_lora   # fusão manual verificada (o merge do PEFT devolvia a base)
merge_lora.fundir(T.BASE, "/scratch/aurora_f2/lora3/adapter", str(md))
src = Path(snapshot_download(T.BASE, allow_patterns=["tokenizer*", "vocab.json", "merges.txt", "special_tokens_map.json"]))
for f in src.iterdir():
    if f.is_file(): shutil.copy(f, md / f.name)
T.export_gguf(md, Path("/scratch/aurora_f2/lora3/gguf")); print("ok gguf")
PY
cd $W; Q=$(ls $W/lora3/gguf/*q4_K_M.gguf | head -1); [ -f "$Q" ] || { echo ESTADO=ERRO; exit 1; }
ollama show $B --modelfile | grep -v '^#' | sed "s#^FROM .*#FROM $Q#" > $W/Modelfile.f3
echo "PARAMETER num_ctx 8192" >> $W/Modelfile.f3
ollama rm aurora-4b-f3 >/dev/null 2>&1; ollama create aurora-4b-f3 -f $W/Modelfile.f3 2>&1 | tail -1
# verificação: o modelo novo tem de ter pesos diferentes da aurora-4b (na ronda 2 não tinha)
B3=$(ollama show aurora-4b-f3 --modelfile | sed -n 's#^FROM .*sha256-##p'); B4=$(ollama show aurora-4b --modelfile | sed -n 's#^FROM .*sha256-##p')
echo "pesos f3=$B3 aurora-4b=$B4 gguf=$(sha256sum $Q | cut -c1-64)"
[ -n "$B3" ] && [ "$B3" != "$B4" ] || { echo "ERRO: aurora-4b-f3 tem os mesmos pesos da aurora-4b"; echo ESTADO=ERRO; exit 1; }
f "6. exames (respostas até 900 tokens, os 4 modelos)"
for m in $B aurora-4b aurora-4b-f3; do python3 avaliar_factos.py exame.jsonl $m | grep "^== \|^   "; livre none; done | tee $R/exame_r3.txt
python3 avaliar_memoria.py pares_situacionais.jsonl knowledge.jsonl aurora-4b-f3 80 | tee $R/memoria_f3.txt
livre none
for m in $(grep -E '^(CORE_PRO_MODEL|CORE_FAST_MODEL)=' /etc/aurora/aurora.env | cut -d= -f2); do   # produção de volta (híbrido: os dois)
  curl -s -m 180 http://127.0.0.1:11434/api/generate -d "{\"model\":\"$m\",\"prompt\":\"ok\",\"keep_alive\":-1,\"options\":{\"num_predict\":1}}" >/dev/null; done
f "FIM"; cat $R/memoria_4b.txt $R/exame_r3.txt $R/memoria_f3.txt; cat $R/resumo3.json
echo ESTADO=PRONTO
