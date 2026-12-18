#!/bin/bash
# Prepara o conjunto de treino da voz da Aurora (Sofia Seabra, LibriVox, domínio público)
# 1) espera pela descarga  2) wav 22,05 kHz mono  3) Whisper corta em frases com texto  4) metadata.csv (formato LJSpeech)
D=/scratch/sofia; L=/root/sofia_dados.log; exec >>$L 2>&1
echo "== $(date) início"
for i in $(seq 1 120); do grep -q DESCARGA_COMPLETA $D/estado.txt 2>/dev/null && break; sleep 30; done
cat $D/estado.txt
mkdir -p $D/wav $D/clips
for f in $D/mp3/*.mp3; do b=$(basename "$f" .mp3); [ -s $D/wav/$b.wav ] || ffmpeg -loglevel error -y -i "$f" -ac 1 -ar 22050 $D/wav/$b.wav; done
echo "wav: $(ls $D/wav | wc -l)"
PY=""
for p in python3 /opt/aurora/venv/bin/python /opt/aurora/core/venv/bin/python /opt/aurora-vozid/venv/bin/python $(ls /opt/*/venv/bin/python /opt/*/*/venv/bin/python 2>/dev/null); do $p -c "import faster_whisper" 2>/dev/null && { PY=$p; break; }; done
echo "python com faster_whisper: ${PY:-NENHUM}"
[ -z "$PY" ] && { pip install -q faster-whisper && PY=python3; }
$PY - <<'PY'
import glob, os, re, csv, subprocess
from faster_whisper import WhisperModel
D="/scratch/sofia"
m=WhisperModel("large-v3",device="cuda",compute_type="float16")
rows=[]; tot=0.0
for w in sorted(glob.glob(D+"/wav/*.wav")):
    b=os.path.basename(w)[:-4]
    segs,_=m.transcribe(w,language="pt",beam_size=5,vad_filter=True,word_timestamps=False,condition_on_previous_text=False)
    segs=list(segs)
    for k,s in enumerate(segs):
        t=s.text.strip(); d=s.end-s.start
        if k==0 and re.search(r"librivox|dom[ií]nio p[uú]blico",t,re.I): continue   # tira a introdução do LibriVox
        if re.search(r"librivox|fim d[oa] cap",t,re.I): continue
        if not (1.5<=d<=14) or len(t)<8 or s.avg_logprob<-0.6 or s.no_speech_prob>0.3: continue
        n=f"{b}_{k:04d}"
        subprocess.run(["ffmpeg","-loglevel","error","-y","-ss",f"{max(0,s.start-0.05):.2f}","-to",f"{s.end+0.15:.2f}","-i",w,"-ac","1","-ar","22050",f"{D}/clips/{n}.wav"],check=True)
        rows.append((n,t)); tot+=d
    print(b,len(rows),round(tot/3600,2),"h",flush=True)
with open(D+"/metadata.csv","w",encoding="utf-8") as f:
    for n,t in rows: f.write(f"{n}|{t}|{t}\n")
print("FRASES",len(rows),"HORAS",round(tot/3600,2))
PY
echo "== $(date) ESTADO=DADOS_PRONTOS"
