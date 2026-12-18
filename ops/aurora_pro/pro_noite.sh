#!/bin/bash
# Aurora Pro · ciclo 1 de madrugada (corre uma vez, em fundo). Não mexe no gateway, no vLLM, no aurora-4b nem no ciclo noturno.
#  1) espera pelas 01:30 (Paris) e pelo fim do ciclo noturno; 2) pára a geração RFT (retoma depois sozinha onde parou);
#  3) o componente do exame filtra os dados; 4) verificação de 2 passos; 5) treino; 6) adaptador -> Ollama «aurora-pro-c1»;
#  7) aurora-pro-c1 no conjunto de DESENVOLVIMENTO v4 (o reservado fica para a decisão final, com autorização).
set -u
P=/opt/aurora-pro; L=/root/pro_noite.log; exec >> $L 2>&1
echo "== $(date) início"; $P/venv/bin/pip install -q xgrammar && echo xgrammar_ok
until [ "$(TZ=Europe/Paris date +%H%M)" -ge 0130 ] && [ "$(TZ=Europe/Paris date +%H%M)" -lt 1200 ]; do sleep 300; done
while systemctl is-active --quiet aurora-noturno.service; do sleep 120; done
echo "== $(date) ciclo noturno terminado"
pkill -f gerar_rft.py; sleep 5
python3 /opt/aurora/exame/teste_isolamento.py --filtrar /scratch/aurora_pro_bruto/rft_c1.jsonl /scratch/aurora_pro/rft_c1.jsonl || { echo FALHA_FILTRO; exit 1; }
wc -l /scratch/aurora_pro/rft_c1.jsonl
livre(){ for m in $(curl -s http://127.0.0.1:11434/api/ps | python3 -c 'import json,sys; print(" ".join(x["name"] for x in json.load(sys.stdin).get("models",[])))'); do curl -s http://127.0.0.1:11434/api/generate -d "{\"model\":\"$m\",\"keep_alive\":0}" >/dev/null; done; }
for i in $(seq 1 24); do livre; sleep 10; L1=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits); [ "$L1" -lt 40000 ] && break; echo "GPU ocupada ($L1 MiB) mesmo sem o Ollama, espero"; sleep 300; done
echo "GPU antes do treino: $(nvidia-smi --query-gpu=memory.used --format=csv,noheader)"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
for t in 1 2 3; do livre; sleep 10; $P/venv/bin/python $P/treinar_pro.py --verificar > /root/pro_verificar.log 2>&1; grep -q FIM_TREINO /root/pro_verificar.log && break; grep -q OutOfMemory /root/pro_verificar.log || break; echo "sem memória (tentativa $t), espero 10 min"; sleep 600; done
tail -5 /root/pro_verificar.log; grep -q FIM_TREINO /root/pro_verificar.log || { echo FALHA_VERIFICACAO; exit 1; }
for t in 1 2 3; do livre; sleep 10; $P/venv/bin/python $P/treinar_pro.py > /root/pro_treino.log 2>&1; grep -q FIM_TREINO /root/pro_treino.log && break; grep -q OutOfMemory /root/pro_treino.log || break; echo "sem memória no treino (tentativa $t), espero 10 min"; sleep 600; done
tail -8 /root/pro_treino.log
D=$(ls -dt /scratch/aurora_pro/ciclo_2*[0-9] 2>/dev/null | head -1); A=$(ls $D/adapter_gguf/*.gguf 2>/dev/null | head -1)
[ -n "$A" ] || { echo FALHA_ADAPTADOR_GGUF; exit 1; }
printf 'FROM qwen4:latest\nADAPTER %s\n' "$A" > $D/Modelfile && ollama create aurora-pro-c1 -f $D/Modelfile && echo "aurora-pro-c1 criado ($A)"
cd /opt/aurora/exame && python3 correr_exame.py dev aurora-pro-c1 > /root/pro_exame_dev.log 2>&1
python3 - <<'PY'
import json
r = json.load(open("/var/lib/aurora/exame/resultados/resumo_dev_v4.json"))
for m, v in r["modelos"].items(): print(m, v["certas"], "/", v["respondidas"], v["por_tipo"])
for c in r["comparacoes"]:
    if "aurora-pro-c1" in (c["a"], c["b"]): print(c)
PY
echo "== $(date) FIM_PRO_NOITE"
# a geração RFT volta a correr para o ciclo 2
cd /opt/aurora/exame && nohup python3 $P/gerar_rft.py /scratch/aurora_pro_bruto/rft_c1.jsonl 300 treino-c1 --k 2 >> /root/pro_rft.log 2>&1 &
