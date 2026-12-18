#!/bin/bash
# LTX-2.5 + IC-LoRA Layout to Render: código (Apache-2.0) em /opt/aurora-ltx e pesos (LTX-2.x Community) em /opt/aurora-ltx/modelos.
# Não toca nos serviços em produção. Os pesos são «gated»: precisam do token HF em /root/.cache/huggingface/token (nunca é mostrado).
set -u
L=/opt/aurora-ltx; M=$L/modelos; mkdir -p $L $M
echo "== código"
[ -d $L/LTX-2 ] || git clone -q --depth 1 https://github.com/Lightricks/LTX-2 $L/LTX-2
cd $L/LTX-2 && git log -1 --format="LTX-2 %h %cd" --date=short
[ -x $L/uv ] || { python3 -m venv $L/uvenv && $L/uvenv/bin/pip install -q uv && ln -sf $L/uvenv/bin/uv $L/uv; }
cd $L/LTX-2 && UV_LINK_MODE=copy $L/uv sync -q --extra natten 2>&1 | tail -3
.venv/bin/python -c "import ltx_pipelines, torch; print('ltx_pipelines ok, torch', torch.__version__, torch.cuda.is_available())"
[ -x .venv/bin/hf ] || $L/uv pip install -q --python .venv/bin/python "huggingface_hub[cli]"
echo "== pesos"
if [ ! -s /root/.cache/huggingface/token ]; then echo "SEM_TOKEN_HF: código instalado, falta o token para descarregar os pesos"; exit 0; fi
export HF_HUB_ENABLE_HF_TRANSFER=0
.venv/bin/hf download Lightricks/LTX-2.5 \
  diffusion_models/ltx-2.5-22b-distilled-transformer-bf16.safetensors \
  text_encoders/gemma4-12b-with-proj-ltx-2.5-bf16.safetensors \
  vae/ltx-2.5-video-vae-bf16.safetensors vae/ltx-2.5-audio-vae-bf16.safetensors \
  latent_upscale_models/ltx-2.5-latent-spatial-upscaler-x2-bf16-1.0.safetensors \
  --local-dir $M/ltx-2.5 2>&1 | tail -2 || { echo FALHA_DOWNLOAD_LTX; exit 1; }
.venv/bin/hf download Lightricks/LTX-2.5-22b-IC-LoRA-Layout-To-Render ltx-2.5-22b-ic-lora-layout-to-render-1.0.safetensors --local-dir $M/l2r 2>&1 | tail -1 || { echo FALHA_DOWNLOAD_L2R; exit 1; }
du -sh $M; echo PESOS_OK
