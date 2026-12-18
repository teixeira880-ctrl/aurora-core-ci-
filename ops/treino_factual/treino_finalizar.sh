#!/bin/bash
# Fim do ciclo factual: o treino terminou, falhou só a conversão GGUF (tokenizador gravado em formato novo).
# Copia o tokenizador original do Qwen para o modelo fundido, converte, cria aurora-4b-f2 e faz o exame «depois».
exec > /root/treino_factual.log 2>&1
W=/scratch/aurora_f2; R=/root/aurora_f2; B=qwen3:4b-instruct-2507-q4_K_M; cd $W || exit 1
( while true; do touch /var/lib/aurora/data/usage/instalacao.jsonl; sleep 120; done ) & VIVO=$!
trap "kill $VIVO" EXIT
f(){ echo "== $(date -u +%T) $*"; }
cat $W/lora/resumo.json 2>/dev/null; cp $W/lora/resumo.json $R/ 2>/dev/null
f "5a. GGUF"
cd /root && /root/venv/bin/python - <<'PY' || { echo ESTADO=ERRO; exit 1; }
import sys, shutil
from pathlib import Path
sys.path.insert(0, "/root"); sys.argv = ["x"]
import train_aurora_lora as T
from huggingface_hub import snapshot_download
md = Path("/scratch/aurora_f2/lora/merged"); assert (md / "config.json").exists(), "falta o modelo fundido"
src = Path(snapshot_download(T.BASE, allow_patterns=["tokenizer*", "vocab.json", "merges.txt", "special_tokens_map.json"]))
for f in src.iterdir():
    if f.is_file(): shutil.copy(f, md / f.name); print("copiado", f.name)
T.export_gguf(md, Path("/scratch/aurora_f2/lora/gguf")); print("ok gguf")
PY
cd $W
f "5b. aurora-4b-f2 no Ollama"
Q=$(ls $W/lora/gguf/*q4_K_M.gguf | head -1); [ -f "$Q" ] || { echo "ERRO: sem GGUF"; echo ESTADO=ERRO; exit 1; }
ollama show $B --modelfile | grep -v '^#' | sed "s#^FROM .*#FROM $Q#" > $W/Modelfile.f2
ollama create aurora-4b-f2 -f $W/Modelfile.f2 2>&1 | tail -1
f "6. exame DEPOIS"
python3 avaliar_factos.py exame.jsonl aurora-4b-f2 | tee $R/exame_depois.txt
curl -s http://127.0.0.1:11434/api/generate -d '{"model":"aurora-4b-f2","keep_alive":0}' >/dev/null
curl -s -m 120 http://127.0.0.1:11434/api/generate -d '{"model":"aurora-4b","prompt":"ok","keep_alive":-1,"options":{"num_predict":1}}' >/dev/null   # produção de volta
cp resultado_*.json $R/ 2>/dev/null
f "FIM"; grep -h "^== \|^   " $R/exame_antes.txt $R/exame_depois.txt
echo ESTADO=PRONTO
