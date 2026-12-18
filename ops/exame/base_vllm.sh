#!/bin/bash
# Linha de base «aurora-4b é nossa» no vLLM (não depende do Ollama, que anda a ser reiniciado).
# aurora-4b: o vLLM de produção (8799). Qwen3-4B base: um vLLM temporário (8803) com o mesmo GGUF de origem; apagado no fim.
D=/scratch/nossa4b; mkdir -p $D; exec > $D/base_vllm.log 2>&1
B=qwen3:4b-instruct-2507-q4_K_M; f(){ echo "== $(date -u +%T) $*"; }
pkill -f "correr_exame.py dev qwen3:4b" && f "exame no Ollama parado (estava a ser cortado pelos reinícios)"
GB=$(ollama show $B --modelfile | sed -n 's#^FROM ##p'); f "GGUF de origem: $GB"
nvidia-smi --query-gpu=memory.used --format=csv,noheader
VE=/opt/aurora-vllm/venv-gguf/bin/vllm
HF_HUB_OFFLINE=1 VLLM_NO_USAGE_STATS=1 nohup $VE serve $GB --tokenizer /opt/aurora-vllm/tokenizer --hf-config-path /opt/aurora-vllm/tokenizer \
  --served-model-name $B --host 127.0.0.1 --port 8803 --gpu-memory-utilization 0.18 --max-model-len 32768 > $D/vllm_base.log 2>&1 & VP=$!
for i in $(seq 1 60); do curl -sf http://127.0.0.1:8803/health >/dev/null && break; sleep 5; done
curl -sf http://127.0.0.1:8803/health >/dev/null || { f "vLLM da base não arrancou"; tail -20 $D/vllm_base.log; kill $VP; exit 1; }
PONTE_PORTA=11438 PONTE_VLLM_PORTA=8799 PONTE_MODELOS=aurora-4b PONTE_SEM_RESERVA=1 nohup python3 /root/nossa_ponte.py > $D/ponte4b.log 2>&1 & P1=$!
PONTE_PORTA=11439 PONTE_VLLM_PORTA=8803 PONTE_MODELOS=$B PONTE_SEM_RESERVA=1 nohup python3 /root/nossa_ponte.py > $D/ponte_base.log 2>&1 & P2=$!
sleep 2; cd $D; cp /root/treino_factual/*.py /root/destilacao_src/*.py /root/noturno_src/*.py . 2>/dev/null
mkdir -p ex; cp /opt/aurora/exame/*.py ex/
for porta in 11438 11439; do
  m=$([ $porta = 11438 ] && echo aurora-4b || echo $B); d=$D/p$porta; mkdir -p $d; cp $D/*.py $d/; cp ex/*.py $d/
  sed -i "s#127.0.0.1:11434#127.0.0.1:$porta#g" $d/*.py
  sed -i 's#def esperar_gpu():#def esperar_gpu():\n    return#' $d/correr_exame.py
  f "parse $m"; (cd $d && python3 avaliar_parse.py /root/noturno/motores_teste.jsonl $m $d/parse.json | tail -1)
  f "factos $m"; (cd $d && python3 avaliar_factos.py /root/aurora_f2/exame.jsonl $m | grep "^== ")
done
f "exame dev (200) nos dois, em paralelo"
(cd $D/p11438 && python3 correr_exame.py dev aurora-4b > $D/exame_4b.txt 2>&1) &
(cd $D/p11439 && python3 correr_exame.py dev $B > $D/exame_base.txt 2>&1) &
wait %1 %2 2>/dev/null; wait
tail -4 $D/exame_4b.txt; tail -4 $D/exame_base.txt
python3 - <<'PY'
import json, glob
for f in sorted(glob.glob("/var/lib/aurora/exame/resultados/dev*/*.jsonl")):
    if "qwen3_4b" in f or "aurora-4b" in f:
        r = [json.loads(l) for l in open(f)]; print("  ", f.split("resultados/")[1], sum(x.get("certo", 0) for x in r), "/", len(r))
PY
kill $P1 $P2 $VP; sleep 5; f "FIM (vLLM temporário e pontes desligados)"; nvidia-smi --query-gpu=memory.used --format=csv,noheader
