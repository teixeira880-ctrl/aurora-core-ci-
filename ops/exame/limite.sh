#!/bin/bash
# Pára a linha de base às 22:45 UTC para deixar a GPU livre ao ciclo noturno (23:00 UTC). O exame retoma mais tarde de onde parou.
nohup bash -c 'while [ $(date -u +%H%M) -lt 2245 ]; do pgrep -f base_vllm.sh >/dev/null || exit 0; sleep 30; done
pkill -f "correr_exame.py dev" ; sleep 20; pkill -f "port 8803"; pkill -f "nossa_ponte.py"
echo "== $(date -u +%T) parado às 22:45 UTC para o ciclo noturno (retoma amanhã)" >> /scratch/nossa4b/base_vllm.log' >/dev/null 2>&1 &
echo "vigia lançada"; date -u +%T
