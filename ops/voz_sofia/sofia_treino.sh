#!/bin/bash
# Treino da voz da Aurora (Sofia Seabra, LibriVox, domínio público) com Piper (piper1-gpl)
# Base: pt_PT tugão medium (dataset CC0) -> warmstart, mesma língua e fonemas
L=/root/sofia_treino.log; exec >>$L 2>&1
D=/scratch/sofia; T=/scratch/aurora-voz-treino; U=/var/lib/aurora/data/usage
# disco / quase cheio: tudo o que é pesado (venv, torch, cache do pip, temporários) vai para /scratch
mkdir -p /scratch/tmp /scratch/pipcache; export TMPDIR=/scratch/tmp PIP_CACHE_DIR=/scratch/pipcache
rm -rf /opt/aurora-voz-treino /root/.cache/pip
df -h / /scratch | tail -2
echo "== $(date) início"
# 1) espera pelos dados
for i in $(seq 1 240); do grep -q ESTADO=DADOS_PRONTOS /root/sofia_dados.log 2>/dev/null && break; sleep 30; done
grep -q ESTADO=DADOS_PRONTOS /root/sofia_dados.log || { echo "ERRO: dados não ficaram prontos"; exit 1; }
grep FRASES /root/sofia_dados.log | tail -1
# mantém a GPU ligada enquanto este script e o treino correrem
mkdir -p $U; PAI=$$; ( while kill -0 $PAI 2>/dev/null || pgrep -f "piper.train" >/dev/null; do touch $U/treino_voz.jsonl; sleep 60; done ) &
# 2) instalação
export DEBIAN_FRONTEND=noninteractive
apt-get install -y -q build-essential cmake ninja-build git curl >/dev/null || apt-get update -q >/dev/null && apt-get install -y -q build-essential cmake ninja-build git curl >/dev/null
[ -d $T/.git ] || git clone -q https://github.com/OHF-voice/piper1-gpl.git $T
cd $T
[ -x .venv/bin/python ] || python3 -m venv .venv
.venv/bin/pip install -q -U pip wheel setuptools cython
.venv/bin/pip install -q -e '.[train]' || { echo "ERRO: pip install"; exit 1; }
bash ./build_monotonic_align.sh || echo "aviso: build_monotonic_align"
.venv/bin/python setup.py build_ext --inplace -q || echo "aviso: build_ext"
.venv/bin/python -c "import torch;print('torch',torch.__version__,'cuda',torch.cuda.is_available())"
# 3) checkpoint base (tugão)
B="https://huggingface.co/datasets/rhasspy/piper-checkpoints/resolve/main/pt/pt_PT/tug%C3%A3o/medium"
mkdir -p $D/base
[ -s $D/base/base.ckpt ] || curl -sfL "$B/epoch%3D1999-step%3D92000.ckpt" -o $D/base/base.ckpt || { echo "ERRO: descarga ckpt"; exit 1; }
[ -s $D/base/config.json ] || curl -sfL "$B/config.json" -o $D/base/config.json
ls -la $D/base
EV=$(python3 -c "import json;print(json.load(open('$D/base/config.json')).get('espeak',{}).get('voice','pt'))" 2>/dev/null); EV=${EV:-pt}
echo "espeak: $EV"
# 4) metadata no formato do piper: ficheiro.wav|texto
python3 - <<'PY'
D="/scratch/sofia"; n=0
with open(D+"/metadata.csv",encoding="utf-8") as f, open(D+"/piper_meta.csv","w",encoding="utf-8") as o:
    for l in f:
        p=l.rstrip("\n").split("|")
        if len(p)<2 or not p[1].strip(): continue
        o.write(f"{p[0]}.wav|{p[1].strip()}\n"); n+=1
print("frases para treino:",n)
PY
# 5) memória da GPU livre -> tamanho do lote
nvidia-smi --query-gpu=name,memory.used,memory.free --format=csv
FREE=$(nvidia-smi --query-gpu=memory.free --format=csv,noheader,nounits | head -1)
BS=32; [ "$FREE" -lt 20000 ] && BS=16; [ "$FREE" -lt 9000 ] && BS=8
[ "$FREE" -lt 5000 ] && { echo "ERRO: GPU sem memória livre ($FREE MiB)"; exit 1; }
echo "lote: $BS (livre ${FREE} MiB)"
# 6) treino
echo "== $(date) ESTADO=TREINO_A_CORRER"
.venv/bin/python -m piper.train fit \
  --data.voice_name aurora_sofia \
  --data.csv_path $D/piper_meta.csv \
  --data.audio_dir $D/clips \
  --model.sample_rate 22050 \
  --data.espeak_voice "$EV" \
  --data.cache_dir $D/cache \
  --data.config_path $D/aurora_sofia.onnx.json \
  --data.batch_size $BS \
  --model.warmstart_ckpt $D/base/base.ckpt \
  --trainer.max_epochs 1000 \
  --trainer.default_root_dir $D/treino
echo "== $(date) ESTADO=TREINO_TERMINOU codigo=$?"
