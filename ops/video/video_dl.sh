#!/bin/bash
# Descarrega candidatos de vídeo para o disco grande (/scratch). Só download: não mexe na produção nem na placa.
export HF_HOME=/scratch/hf TMPDIR=/scratch/tmp; mkdir -p /scratch/video_modelos /scratch/tmp
PY=$(ls /root/venv/bin/python /scratch/styletts2/venv/bin/python 2>/dev/null | head -1)
df -h /scratch | tail -1
for R in Lightricks/LTX-2.5 Wan-AI/Wan2.2-T2V-A14B-Diffusers Wan-AI/Wan2.2-I2V-A14B-Diffusers; do
  echo "== $(date +%H:%M) $R"
  $PY - "$R" <<'P'
import sys
from huggingface_hub import snapshot_download, HfApi
r = sys.argv[1]
try:
    info = HfApi().model_info(r, files_metadata=True)
    print("  licença:", (info.card_data or {}).get("license") if info.card_data else "?", "| tamanho: %.1f GB" % (sum((s.size or 0) for s in info.siblings) / 1e9))
    p = snapshot_download(r, local_dir="/scratch/video_modelos/" + r.split("/")[1], max_workers=8)
    print("  OK", p)
except Exception as e:
    print("  ERRO", type(e).__name__, str(e)[:200])
P
done
for d in /scratch/video_modelos/*; do echo "== $d"; ls $d | head -12; head -5 $d/LICENSE* 2>/dev/null; done
df -h /scratch | tail -1; echo FIM_VIDEO_DL
