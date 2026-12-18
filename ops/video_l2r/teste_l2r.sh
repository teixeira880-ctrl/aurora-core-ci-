#!/bin/bash
# Teste do LTX-2.5 + IC-LoRA Layout to Render: órbita de 90° da moradia de teste. Não mexe em serviços.
# Modo --offload cpu: o transformador fica na RAM e passa para a GPU camada a camada (cabe ao lado dos LLMs).
set -u
L=/opt/aurora-ltx; M=$L/modelos/ltx-2.5; R=/root/l2r; mkdir -p $R; cd $R
[ -f $M/diffusion_models/ltx-2.5-22b-distilled-transformer-bf16.safetensors ] || { echo SEM_PESOS; exit 1; }
PROMPT="Photorealistic architectural video of a single-storey house: white rendered walls, red clay tile roof, wooden front door, dark window frames with glass reflections, grey paved driveway, green lawn, clear late-afternoon daylight with soft shadows, smooth slow camera orbit, sharp detail."
echo "== 1) fotograma 0 fotorrealista (FLUX.2 klein)"
/opt/aurora/venv/bin/python3 - <<P
import base64, json, urllib.request, time
from PIL import Image
t = time.time()
b = base64.b64encode(open("$R/fotograma0.png", "rb").read()).decode()
p = ("Turn this 3D model render into a photorealistic architectural photograph. Keep exactly the same building, geometry, proportions, camera angle, "
     "number and position of windows and door, and the same materials: white rendered walls, red clay tile roof, wooden front door, grey paved driveway, lawn. "
     "Natural late-afternoon daylight, soft realistic shadows, real textures, high detail. No text.")
r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8793/editar", json.dumps({"prompt": p, "imagem_base64": b, "largura": 1280, "altura": 704, "forca": 0.55}).encode(), {"Content-Type": "application/json"}), timeout=600))
open("$R/frame0_foto.jpg", "wb").write(base64.b64decode(r["base64"])); im = Image.open("$R/frame0_foto.jpg")
if im.size != (1280, 704): im.resize((1280, 704)).save("$R/frame0_foto.jpg", quality=95)
print("fotograma 0:", r.get("motor"), round(time.time() - t, 1), "s")
P
free -g | head -2
echo "== 2) vídeo"
( while true; do nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits >> $R/vram.txt; sleep 2; done ) & MON=$!
cd $L/LTX-2; T0=$(date +%s)
.venv/bin/python -m ltx_pipelines.ic_lora \
  --transformer-path $M/diffusion_models/ltx-2.5-22b-distilled-transformer-bf16.safetensors \
  --text-encoder-path $M/text_encoders/gemma4-12b-with-proj-ltx-2.5-bf16.safetensors \
  --video-vae-path $M/vae/ltx-2.5-video-vae-bf16.safetensors --audio-vae-path $M/vae/ltx-2.5-audio-vae-bf16.safetensors \
  --spatial-upsampler-path $M/latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors \
  --lora $L/modelos/l2r/ltx-2.5-22b-ic-lora-layout-to-render-1.0.safetensors 1.0 \
  --video-conditioning $R/layout_casa.mp4 1.0 --image $R/frame0_foto.jpg 0 1.0 \
  --prompt "$PROMPT" --height 704 --width 1280 --num-frames 121 --frame-rate 24 \
  --quantization fp8-cast --offload ${OFFLOAD:-cpu} --seed 42 --output-path $R/l2r_teste.mp4 > $R/ltx.log 2>&1
RC=$?; kill $MON 2>/dev/null
echo "rc=$RC tempo=$(( $(date +%s) - T0 )) s; pico VRAM total (com LLMs) $(sort -n $R/vram.txt | tail -1) MiB; base $(head -1 $R/vram.txt) MiB"
grep -v -E "it/s\]|^\s*$" $R/ltx.log | tail -12 | cut -c1-240
ls -la $R/l2r_teste.mp4 2>/dev/null
