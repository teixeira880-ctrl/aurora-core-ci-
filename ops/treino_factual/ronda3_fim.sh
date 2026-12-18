#!/bin/bash
# Fim da ronda 3 (criar aurora-4b-f3 a partir do GGUF já feito + exames), para quando só o «ollama create» falhou.
# Ronda 3: (1) diagnóstico de memorização da f2; (2) pares situacionais; (3) treino 6 épocas lr 2e-4; (4) exames.
exec > /root/ronda3_fim.log 2>&1
export HOME=${HOME:-/root}   # o ollama CLI falha sem HOME (systemd não o define)
W=/scratch/aurora_f2; R=/root/aurora_f2; G=qwen3:30b-a3b-instruct-2507-q4_K_M; B=qwen3:4b-instruct-2507-q4_K_M
( while true; do touch /var/lib/aurora/data/usage/instalacao.jsonl; sleep 120; done ) & VIVO=$!
trap "kill $VIVO" EXIT
f(){ echo "== $(date -u +%T) $*"; }
livre(){ for m in $(curl -s http://127.0.0.1:11434/api/ps | python3 -c 'import json,sys; print(" ".join(x["name"] for x in json.load(sys.stdin).get("models",[])))'); do
  [ "$m" = "$1" ] || curl -s http://127.0.0.1:11434/api/generate -d "{\"model\":\"$m\",\"keep_alive\":0}" >/dev/null; done; }
cd $W || exit 1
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
