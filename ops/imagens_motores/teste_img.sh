#!/bin/bash
# Venv próprio + download Qwen-Image-2512 e FLUX.2 klein 4B (Apache-2.0) para /scratch; corre o teste em segundo plano.
# Não altera o serviço aurora-img nem o gateway. Log: /root/img_teste/img.log
mkdir -p /root/img_teste /scratch/img_modelos /scratch/tmp; mv /root/img_teste_in/* /root/img_teste/ 2>/dev/null
cat > /root/img_teste/correr.sh <<'EOS'
export HF_HOME=/scratch/hf TMPDIR=/scratch/tmp PIP_CACHE_DIR=/scratch/pipcache PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
V=/scratch/img_venv
if [ ! -x $V/bin/python ]; then
  python3 -m venv $V && $V/bin/pip install -q --upgrade pip
  $V/bin/pip install -q torch torchvision --index-url https://download.pytorch.org/whl/cu124
  $V/bin/pip install -q "git+https://github.com/huggingface/diffusers" transformers accelerate sentencepiece protobuf pillow huggingface_hub safetensors
fi
$V/bin/python -c "import torch,diffusers;print('torch',torch.__version__,'diffusers',diffusers.__version__)"
for R in Qwen/Qwen-Image-2512 black-forest-labs/FLUX.2-klein-4B; do
  $V/bin/python -c "from huggingface_hub import snapshot_download as s;import sys;print(s(sys.argv[1],local_dir='/scratch/img_modelos/'+sys.argv[1].split('/')[1],max_workers=8))" $R 2>&1 | tail -2
done
du -sh /scratch/img_modelos/*; nvidia-smi --query-gpu=memory.used --format=csv,noheader
cd /root/img_teste && HF_HUB_OFFLINE=0 $V/bin/python -I teste_img.py /root/img_teste 2>&1 | grep -vE "it/s|s/it"
echo FIM_TESTE $(date +%H:%M)
EOS
nohup bash /root/img_teste/correr.sh > /root/img_teste/img.log 2>&1 &
sleep 3; echo "lançado $!"
