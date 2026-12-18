#!/bin/bash
# O vocabulário do StyleTTS2 não tem o til combinante (U+0303): as nasais (ão, ã, õ) eram descartadas.
# Mapeia-o para "ʴ" (símbolo existente e não usado em pt) e recomeça o treino.
pkill -f "[t]rain_finetune.py"; pkill -f "[s]tyletts2_sofia.sh"; sleep 8
cd /scratch/styletts2/data
grep -c $'̃' train_list.txt
sed -i 's/\xcc\x83/ʴ/g' train_list.txt val_list.txt ood.txt
grep -c $'̃' train_list.txt; grep -c "ʴ" train_list.txt
/scratch/styletts2/venv/bin/python - <<'PY'
import sys; sys.path.insert(0,"/scratch/styletts2/StyleTTS2")
from text_utils import TextCleaner
t=TextCleaner(); fora=set()
for l in open("/scratch/styletts2/data/train_list.txt"):
    for ch in l.split("|")[1]:
        if ch not in t.word_index_dictionary: fora.add(ch)
print("símbolos fora do vocabulário:", [hex(ord(c)) for c in fora])
PY
rm -rf /scratch/styletts2/Models/Sofia
nohup bash /root/styletts2_sofia.sh > /root/styletts2_sofia.log 2>&1 &
echo relancado
