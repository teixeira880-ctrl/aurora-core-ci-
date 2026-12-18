#!/bin/bash
# Ambiente isolado em /scratch (venv próprio) + download PaddleOCR-VL-1.6 (Apache-2.0) e GUI-Owl-1.5-8B-Instruct (MIT).
# Não mexe no gateway, no Ollama nem nos serviços. Corre em segundo plano; log em /root/vis/vis.log.
mkdir -p /root/vis /scratch/visao_modelos /scratch/tmp; mv /root/vis_teste/* /root/vis/ 2>/dev/null
cat > /root/vis/correr.sh <<'EOS'
set -x
export HF_HOME=/scratch/hf TMPDIR=/scratch/tmp PIP_CACHE_DIR=/scratch/pipcache
V=/scratch/visao_venv
if [ ! -x $V/bin/python ]; then
  python3 -m venv $V
  $V/bin/pip install -q --upgrade pip
  $V/bin/pip install -q torch torchvision --index-url https://download.pytorch.org/whl/cu124
  $V/bin/pip install -q "transformers>=4.57" accelerate pillow pymupdf huggingface_hub einops sentencepiece safetensors
fi
$V/bin/python -c "import torch,transformers;print('torch',torch.__version__,'tf',transformers.__version__,torch.cuda.is_available())"
for R in PaddlePaddle/PaddleOCR-VL-1.6 mPLUG/GUI-Owl-1.5-8B-Instruct; do
  $V/bin/python -c "from huggingface_hub import snapshot_download as s;import sys;print(s(sys.argv[1],local_dir='/scratch/visao_modelos/'+sys.argv[1].split('/')[1],max_workers=8))" $R
done
du -sh /scratch/visao_modelos/*
nvidia-smi --query-gpu=memory.used --format=csv,noheader
cd /root/vis && $V/bin/python -I teste_vis.py /root/vis
echo FIM_VIS $(date +%H:%M)
EOS
nohup bash /root/vis/correr.sh > /root/vis/vis.log 2>&1 &
sleep 3; echo "lançado $!"; df -h /scratch | tail -1
