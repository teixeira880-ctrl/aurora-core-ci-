#!/bin/bash
# Voz PT-PT: LibriVox «Os Fidalgos da Casa Mourisca» lido por L.S.B. (Sofia) Seabra — domínio público
set -e
D=/scratch/sofia; mkdir -p $D/mp3 /root/sofia_amostras; cd $D
ID=os_fidalgos_da_casa_mourisca_2110_librivox
curl -sL "https://archive.org/metadata/$ID" -o meta.json
python3 - <<'PY' > lista.txt
import json; m=json.load(open('/scratch/sofia/meta.json'))
fs=sorted(f['name'] for f in m['files'] if f['name'].endswith('_64kb.mp3'))
print("\n".join(fs))
PY
echo "ficheiros: $(wc -l < lista.txt)"
P=$(sed -n 2p lista.txt)
curl -sL "https://archive.org/download/$ID/$P" -o "mp3/$P"
ffmpeg -y -loglevel error -ss 75 -t 25 -i "mp3/$P" -ac 1 -b:a 96k /root/sofia_amostras/Voz_Sofia_PT.mp3
ffprobe -v error -show_entries format=duration -of csv=p=0 /root/sofia_amostras/Voz_Sofia_PT.mp3
# resto em segundo plano
nohup bash -c "cd $D; while read f; do [ -s mp3/\$f ] || curl -sL https://archive.org/download/$ID/\$f -o mp3/\$f; done < lista.txt; echo DESCARGA_COMPLETA \$(ls mp3 | wc -l) \$(du -sh mp3 | cut -f1) > estado.txt" >/dev/null 2>&1 &
echo ESTADO=AMOSTRA_PRONTA
