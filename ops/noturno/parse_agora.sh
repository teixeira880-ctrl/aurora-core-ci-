#!/bin/bash
while pgrep -f "[e]xames_agora.sh" >/dev/null; do sleep 10; done
A=$(find /root -maxdepth 3 -name avaliar_parse.py | head -1); echo "script: $A"
D=/scratch/exp_fusao/ex; cp $(dirname $A)/*.py $D/; cd $D
for m in aurora-4b aurora-4b-x20261210; do echo "== parse $m"; python3 avaliar_parse.py /root/noturno/motores_teste.jsonl $m /scratch/exp_fusao/parse_$m.json 2>&1 | tail -3; done
echo FIM_PARSE
