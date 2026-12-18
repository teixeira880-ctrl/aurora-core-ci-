#!/bin/bash
export HOME=${HOME:-/root}   # o ollama CLI falha sem HOME (systemd não o define)
# Noite: primeiro a ronda 3 (treino factual), depois o ciclo de destilação.
bash /root/treino_factual/ronda3.sh; cp /root/treino_factual.log /root/treino_factual_r3.log
bash /root/destilacao_src/ciclo_destilacao.sh
