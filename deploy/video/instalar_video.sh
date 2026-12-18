#!/bin/bash
# Instala o gerador de vídeos da Aurora (Wan 2.2 TI2V-5B, Apache-2.0) — corre em segundo plano; registo em /root/instalar_video.log
exec > /root/instalar_video.log 2>&1
set -x
D=/opt/aurora-video; mkdir -p $D/hf /var/lib/aurora-video
echo "== disco"; df -h /opt | tail -1
LIVRE=$(df --output=avail -BG /opt | tail -1 | tr -dc 0-9); [ "$LIVRE" -lt 45 ] && { echo "ERRO: só ${LIVRE} GB livres (precisa ~45)"; echo ESTADO=FALHOU; exit 1; }
command -v ffmpeg >/dev/null || apt-get install -y -q ffmpeg
[ -x $D/venv/bin/python ] || python3 -m venv $D/venv
$D/venv/bin/pip install -q --upgrade pip
$D/venv/bin/pip install -q torch torchvision --index-url https://download.pytorch.org/whl/cu124 || { echo ESTADO=FALHOU; exit 1; }
$D/venv/bin/pip install -q "diffusers>=0.35" "transformers>=4.49" accelerate ftfy sentencepiece protobuf huggingface_hub \
  "imageio[ffmpeg]" imageio-ffmpeg pillow || { echo ESTADO=FALHOU; exit 1; }
echo "== download do modelo Wan 2.2 TI2V-5B"
HF_HOME=$D/hf $D/venv/bin/python -c "
from huggingface_hub import snapshot_download
snapshot_download('Wan-AI/Wan2.2-TI2V-5B-Diffusers', ignore_patterns=['*.md','*.png','*.jpg','*.mp4','*.gif','assets/*','examples/*'])
print('download ok')" || { echo ESTADO=FALHOU; exit 1; }
cp /root/video/servico_video.py $D/servico_video.py
cat > /etc/systemd/system/aurora-video.service <<UNIT
[Unit]
Description=Aurora - gerador de videos (Wan 2.2 TI2V-5B, local)
After=network.target
[Service]
Environment=HF_HOME=$D/hf
Environment=HF_HUB_OFFLINE=1
Environment=PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
ExecStart=$D/venv/bin/python $D/servico_video.py
Restart=on-failure
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload && systemctl enable --now aurora-video && sleep 5
systemctl is-active aurora-video; curl -s http://127.0.0.1:8794/
echo "== teste: 5 s"
ID=$(curl -s -m 30 http://127.0.0.1:8794/gerar -H 'Content-Type: application/json' -d '{"prompt":"a small red boat sailing on a calm lake at sunrise, cinematic","segundos":5}' | python3 -c "import sys,json;print(json.load(sys.stdin)['id'])")
for i in $(seq 1 120); do
  sleep 15; E=$(curl -s http://127.0.0.1:8794/estado/$ID); echo "$E"
  echo "$E" | grep -q '"pronto"\|"erro"' && break
done
curl -s -o /root/teste_video.mp4 -w "mp4: %{size_download} bytes\n" http://127.0.0.1:8794/video/$ID
curl -s http://127.0.0.1:8794/
echo "$E" | grep -q '"pronto"' && echo ESTADO=PRONTO || echo ESTADO=FALHOU
