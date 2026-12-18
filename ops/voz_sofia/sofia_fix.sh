#!/bin/bash
# Treino da voz: o ModelCheckpoint do piper procura «val_mos», que esta versão não calcula → usar val_loss (mínimo)
T=/scratch/aurora-voz-treino
F=$(grep -rl "val_mos" $T --include=*.py 2>/dev/null | head -3); echo "ficheiros: $F"
for f in $F; do cp $f $f.orig 2>/dev/null; grep -n "val_mos" $f | head -3
  python3 - "$f" <<'PY'
import re, sys
p = sys.argv[1]; s = open(p).read()
s = re.sub(r'monitor\s*=\s*["\']val_mos["\']', 'monitor="val_loss"', s)
s = re.sub(r'(monitor="val_loss"[^)]*?)mode\s*=\s*["\']max["\']', r'\1mode="min"', s, flags=re.S)
open(p, "w").write(s)
PY
  grep -n "monitor\|mode=" $f | head -4; done
[ -z "$F" ] && { echo "ERRO: val_mos não encontrado"; exit 1; }
pkill -f '^bash /root/sofia_treino'; sleep 1
nohup bash /root/sofia_treino.sh >/dev/null 2>&1 & echo "relançado"
sleep 240; tail -c 1500 /root/sofia_treino.log | tr '\r' '\n' | grep -E "Epoch|ERRO|Error|ESTADO" | tail -4
nvidia-smi --query-gpu=memory.used,memory.free --format=csv,noheader
