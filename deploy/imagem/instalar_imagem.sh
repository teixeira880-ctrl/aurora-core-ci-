#!/bin/bash
# Instala o gerador de imagens da Aurora (Z-Image-Turbo, Apache-2.0) — corre em segundo plano; registo em /root/instalar_imagem.log
exec > /root/instalar_imagem.log 2>&1
set -x
D=/opt/aurora-img; mkdir -p $D/hf
echo "== GPU antes"; nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader; nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv,noheader
echo "== disco"; df -h /opt | tail -1
LIVRE=$(df --output=avail -BG /opt | tail -1 | tr -dc 0-9); [ "$LIVRE" -lt 40 ] && { echo "ERRO: só ${LIVRE} GB livres (precisa ~40)"; echo ESTADO=FALHOU; exit 1; }
[ -x $D/venv/bin/python ] || python3 -m venv $D/venv
$D/venv/bin/pip install -q --upgrade pip
$D/venv/bin/pip install -q torch --index-url https://download.pytorch.org/whl/cu124 || { echo ESTADO=FALHOU; exit 1; }
$D/venv/bin/pip install -q --upgrade "diffusers>=0.36" "transformers>=4.51" accelerate sentencepiece protobuf huggingface_hub pillow || { echo ESTADO=FALHOU; exit 1; }
echo "== download do modelo Z-Image-Turbo (~33 GB, sem conta)"
HF_HOME=$D/hf $D/venv/bin/python -c "
from huggingface_hub import snapshot_download
snapshot_download('Tongyi-MAI/Z-Image-Turbo', ignore_patterns=['*.md','*.png','*.jpg','*.webp','assets/*'])
print('download ok')" || { echo ESTADO=FALHOU; exit 1; }
cp /root/imagem/servico_imagem.py $D/servico_imagem.py
cat > /etc/systemd/system/aurora-img.service <<UNIT
[Unit]
Description=Aurora - gerador de imagens (Z-Image-Turbo, local)
After=network.target
[Service]
Environment=HF_HOME=$D/hf
Environment=HF_HUB_OFFLINE=1
Environment=PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
ExecStart=$D/venv/bin/python $D/servico_imagem.py
Restart=on-failure
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload && systemctl enable aurora-img && systemctl restart aurora-img && sleep 5
systemctl is-active aurora-img; curl -s http://127.0.0.1:8793/
echo "== GPU antes do teste"; nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader
USADA=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | head -1); TOTAL=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | head -1)
if [ $((TOTAL-USADA)) -lt 10000 ]; then echo "VRAM livre $((TOTAL-USADA)) MB < 10000: teste adiado (o treino ocupa a GPU). Instalado e pronto."; echo ESTADO=INSTALADO_SEM_TESTE; exit 0; fi
t0=$(date +%s)
curl -s -m 600 http://127.0.0.1:8793/gerar -H 'Content-Type: application/json' -d '{"prompt":"a red apple on a wooden table, photo","largura":512,"altura":512}' > /root/teste_img.json
python3 -c "import json,base64;d=json.load(open('/root/teste_img.json'));print('erro' in d and d or ('IMAGEM OK', len(base64.b64decode(d['base64'])),'bytes', d['tempo_s'],'s'))"
echo "total incl. carregar: $(( $(date +%s)-t0 )) s"
curl -s -m 300 http://127.0.0.1:8793/gerar -H 'Content-Type: application/json' -d '{"prompt":"a modern house at sunset","largura":1024,"altura":1024}' | python3 -c "import sys,json;d=json.load(sys.stdin);print('2a imagem', d.get('tempo_s'), 's', d.get('erro',''))"
nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader
echo ESTADO=PRONTO
