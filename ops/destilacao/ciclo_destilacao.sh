#!/bin/bash
# Ciclo de destilação: os professores (30B e DeepSeek) ensinam a aurora-4b. Não troca o modelo de produção: só mede e relata.
exec > /root/destilacao.log 2>&1
export HOME=${HOME:-/root}   # o ollama CLI falha sem HOME (systemd não o define)
D=/root/destilacao; W=/scratch/dest; S=/root/treino_factual; DATA=$(date -u +%Y%m%d); B=qwen3:4b-instruct-2507-q4_K_M; G=qwen3:30b-a3b-instruct-2507-q4_K_M
mkdir -p $D $W; cp $S/*.py $W/ 2>/dev/null; cp /root/destilacao_src/*.py $W/; cd $W || exit 1
( while true; do touch /var/lib/aurora/data/usage/instalacao.jsonl; sleep 120; done ) & VIVO=$!; trap "kill $VIVO" EXIT
f(){ echo "== $(date -u +%T) $*"; }
f "1. exemplos dos professores (gerados esta noite)"
python3 gerar_professor.py $D/professor_$DATA.jsonl 6
f "2. teste fixo (nunca entra no treino) e mistura"
cat $D/professor_*.jsonl /var/lib/aurora/data/destilacao/*.jsonl 2>/dev/null > $W/todos.jsonl; wc -l < $W/todos.jsonl
[ -f $D/teste.jsonl ] || shuf -n 120 --random-source=<(yes) $W/todos.jsonl > $D/teste.jsonl
FAT=""; for x in /root/aurora_f2/pares.jsonl /root/aurora_f2/pares_situacionais.jsonl; do [ -f $x ] && FAT="$FAT $x"; done
rm -rf $W/sft; python3 construir_mix_dest.py $W/sft $D/teste.jsonl /root/aurora_sft/train.jsonl $W/todos.jsonl $FAT || { echo ESTADO=ERRO; exit 1; }
f "3. treino (aluno: Qwen3-4B base + LoRA r=64, lr 1e-4, 2 épocas)"
for m in $(curl -s http://127.0.0.1:11434/api/ps | python3 -c 'import json,sys; print(" ".join(x["name"] for x in json.load(sys.stdin).get("models",[])))'); do
  curl -s http://127.0.0.1:11434/api/generate -d "{\"model\":\"$m\",\"keep_alive\":0}" >/dev/null; done
curl -s -m 10 -X POST http://127.0.0.1:8794/libertar >/dev/null
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True; rm -rf $W/lora
/root/venv/bin/python /root/train_aurora_lora.py --data $W/sft --out $W/lora --max-samples 0 --epochs 2 --lr 1e-4 --rank 64 --max-len 2048 --batch 2 --accum 8 --no-gguf || { echo ESTADO=ERRO; exit 1; }
cp $W/lora/resumo.json $D/resumo_$DATA.json
f "4. GGUF + aurora-4b-d$DATA"
cd /root && /root/venv/bin/python - <<'PY' || { echo ESTADO=ERRO; exit 1; }
import sys, shutil
from pathlib import Path
sys.path.insert(0, "/root"); sys.argv = ["x"]
import train_aurora_lora as T
from huggingface_hub import snapshot_download
md = Path("/scratch/dest/lora/merged")
import shutil as _sh; _sh.rmtree(md, ignore_errors=True)
sys.path.insert(0, "/root/treino_factual"); import merge_lora   # fusão manual verificada (o merge do PEFT devolvia a base)
merge_lora.fundir(T.BASE, "/scratch/dest/lora/adapter", str(md))
src = Path(snapshot_download(T.BASE, allow_patterns=["tokenizer*", "vocab.json", "merges.txt", "special_tokens_map.json"]))
for f in src.iterdir():
    if f.is_file(): shutil.copy(f, md / f.name)
T.export_gguf(md, Path("/scratch/dest/lora/gguf")); print("ok gguf")
PY
cd $W; Q=$(ls $W/lora/gguf/*q4_K_M.gguf | head -1); N=aurora-4b-d$DATA
mkdir -p /root/destilacao/gguf; cp $Q /root/destilacao/gguf/$N.gguf   # guardado no disco permanente (o /scratch apaga-se)
ollama show $B --modelfile | grep -v '^#' | sed "s#^FROM .*#FROM /root/destilacao/gguf/$N.gguf#" > $W/Modelfile.d; echo "PARAMETER num_ctx 8192" >> $W/Modelfile.d
ollama rm $N >/dev/null 2>&1; ollama create $N -f $W/Modelfile.d 2>&1 | tail -1
B1=$(ollama show $N --modelfile | sed -n 's#^FROM .*sha256-##p'); B2=$(ollama show aurora-4b --modelfile | sed -n 's#^FROM .*sha256-##p')
[ -n "$B1" ] && [ "$B1" != "$B2" ] || { echo "ERRO: $N tem os mesmos pesos da aurora-4b"; echo ESTADO=ERRO; exit 1; }
f "5. avaliação (aluno novo vs aurora-4b atual; 30B como referência nos factos)"
python3 juiz.py $D/teste.jsonl aurora-4b $N | tee $D/juiz_$DATA.txt
for m in aurora-4b $N $G; do python3 avaliar_factos.py /root/aurora_f2/exame.jsonl $m | grep "^== "; done | tee $D/factos_$DATA.txt
f "6. produção de volta"
for m in $(grep -E '^(CORE_PRO_MODEL|CORE_FAST_MODEL|CORE_THINK_MODEL)=' /etc/aurora/aurora.env | cut -d= -f2); do
  curl -s -m 300 http://127.0.0.1:11434/api/generate -d "{\"model\":\"$m\",\"prompt\":\"ok\",\"keep_alive\":-1,\"options\":{\"num_predict\":1}}" >/dev/null; done
{ echo "Destilação $DATA"; cat $D/resumo_$DATA.json $D/juiz_$DATA.txt $D/factos_$DATA.txt
  echo "Critério para a aurora-4b substituir os professores: nota do juiz ≥ 4,0 e factos ≥ os do 30B — decisão do utilizador, nunca automática."; } > $D/relatorio_$DATA.txt
f "FIM"; cat $D/relatorio_$DATA.txt; echo ESTADO=PRONTO
