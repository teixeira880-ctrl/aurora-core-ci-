#!/bin/bash
# Voz própria da Aurora (Sofia, domínio público) com StyleTTS2 (código MIT). Tudo em /scratch.
set -o pipefail
R=/scratch/styletts2; mkdir -p $R; cd $R
export TMPDIR=$R/tmp PIP_CACHE_DIR=$R/pipcache HF_HOME=$R/hf; mkdir -p $TMPDIR
f(){ echo "== $(date +%H:%M) $*"; }
f "1. parar o Piper (estagnado em val_mel ~0,45; checkpoints mantidos)"
pkill -f "[s]ofia_treino" ; pkill -f "[p]iper[.]train"; sleep 10; nvidia-smi --query-gpu=memory.used --format=csv,noheader
f "2. código e ambiente"
[ -d StyleTTS2 ] || git clone -q https://github.com/yl4579/StyleTTS2
which espeak-ng >/dev/null || apt-get install -y -qq espeak-ng >/dev/null
[ -x venv/bin/python ] || python3 -m venv venv
V=$R/venv/bin; $V/pip install -q torch torchaudio --index-url https://download.pytorch.org/whl/cu124
$V/pip install -q SoundFile munch pydub pyyaml librosa nltk matplotlib accelerate transformers einops einops-exts tqdm phonemizer huggingface_hub tensorboard pandas scipy click "git+https://github.com/resemble-ai/monotonic_align.git" || { echo ERRO_PIP; exit 1; }
f "3. modelo pré-treinado LibriTTS"
$V/python -c "
from huggingface_hub import hf_hub_download as d
for f in ['Models/LibriTTS/epochs_2nd_00020.pth','Models/LibriTTS/config.yml']: print(d('yl4579/StyleTTS2-LibriTTS', f, local_dir='$R/pre'))" || { echo ERRO_PRE; exit 1; }
f "4. dados: 24 kHz + fonemas pt (europeu)"
M=$(find /scratch/sofia -maxdepth 3 -name "*.csv" | grep -v treino | head -1); echo "metadados: $M"; head -2 "$M"
[ -s data/train_list.txt ] || $V/python - "$M" <<'PY'
import sys, os, csv, random, subprocess, librosa, soundfile as sf
from phonemizer.backend import EspeakBackend
m=sys.argv[1]; base=os.path.dirname(m); out="/scratch/styletts2/data/wavs"; os.makedirs(out, exist_ok=True)
rows=[l.rstrip("\n").split("|") for l in open(m, encoding="utf-8") if "|" in l]
be=EspeakBackend("pt", preserve_punctuation=True, with_stress=True)
idx={}
for d,_,fs in os.walk("/scratch/sofia"):
    if "/treino" in d: continue
    for x in fs:
        if x.endswith(".wav"): idx.setdefault(x[:-4], os.path.join(d,x))
print("wavs encontrados", len(idx))
items=[]
for r in rows:
    nid, txt = os.path.basename(r[0]).replace(".wav",""), r[-1]
    src=idx.get(nid)
    if not src: continue
    dst=os.path.join(out, nid+".wav")
    if not os.path.exists(dst):
        y,_=librosa.load(src, sr=24000); sf.write(dst, y, 24000)
    items.append((nid+".wav", txt))
print("pares", len(items))
fon=be.phonemize([t for _,t in items], strip=True, njobs=8)
L=[f"{w}|{p}|0" for (w,_),p in zip(items,fon) if p.strip()]
random.seed(7); random.shuffle(L); n=max(40,len(L)//33)
open("/scratch/styletts2/data/val_list.txt","w").write("\n".join(L[:n])+"\n")
open("/scratch/styletts2/data/train_list.txt","w").write("\n".join(L[n:])+"\n")
open("/scratch/styletts2/data/ood.txt","w").write("\n".join(x.split("|")[1]+"|0" for x in L[:n])+"\n")
print("frases", len(L), "validação", n); print(L[0])
PY
[ -s data/train_list.txt ] || { echo ERRO_DADOS; exit 1; }
f "5. configuração (fine-tune, 25 épocas)"
rm -f /scratch/styletts2/config_sofia.yml; $V/python - <<'PY'
import yaml
c=yaml.safe_load(open("/scratch/styletts2/StyleTTS2/Configs/config_ft.yml"))
c["log_dir"]="/scratch/styletts2/Models/Sofia"; c["epochs"]=25; c["batch_size"]=2; c["max_len"]=300
c["pretrained_model"]="/scratch/styletts2/pre/Models/LibriTTS/epochs_2nd_00020.pth"; c["load_only_params"]=True
c["data_params"].update(train_data="/scratch/styletts2/data/train_list.txt", val_data="/scratch/styletts2/data/val_list.txt",
  root_path="/scratch/styletts2/data/wavs", OOD_data="/scratch/styletts2/data/ood.txt")
c["loss_params"]["diff_epoch"]=5; c["loss_params"]["joint_epoch"]=12
yaml.safe_dump(c, open("/scratch/styletts2/config_sofia.yml","w"), allow_unicode=True); print("config ok")
PY
f "6. treino (pára sozinho às 22:40 UTC para deixar a GPU ao ciclo noturno)"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
export TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD=1  # checkpoints do autor oficial (repo yl4579)
cd $R/StyleTTS2; $V/python -c "import train_finetune" 2>&1 | tail -3
FIM=$(date -u -d "22:40" +%s); S=$(( FIM - $(date -u +%s) )); [ $S -gt 600 ] || S=600
timeout $S $V/python train_finetune.py --config_path $R/config_sofia.yml > $R/treino.log 2>&1
f "treino terminado (código $?)"; tail -5 $R/treino.log
