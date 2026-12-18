#!/bin/bash
# Lança em segundo plano o teste Wan 5B vs A14B. Não pára o Ollama nem o serviço de vídeo.
echo "== download (video_dl.log)"; tail -6 /root/video_dl.log 2>/dev/null
du -sh /scratch/video_modelos/* 2>/dev/null
echo "== ciclo noturno: $(systemctl is-active aurora-noturno.service 2>/dev/null)"
echo "== serviço vídeo"; systemctl cat aurora-video 2>/dev/null | grep -E "ExecStart|WorkingDirectory|Environment" | sed 's/TOKEN=.*/TOKEN=***/'
nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader
free -g | head -2

# python do serviço de vídeo (já tem diffusers com Wan)
PY=$(systemctl cat aurora-video 2>/dev/null | grep -oE '/[^ ]*/bin/python[0-9.]*' | head -1)
[ -x "$PY" ] || PY=$(ls /opt/aurora-video/venv/bin/python /opt/aurora-video/*/bin/python 2>/dev/null | head -1)
echo "python=$PY"; $PY -c "import diffusers,torch;print('diffusers',diffusers.__version__,'torch',torch.__version__)"

# pasta do 5B atual (procura model_index.json)
M5=$(find /opt/aurora-video /scratch /root/.cache/huggingface -maxdepth 7 -name model_index.json -path "*TI2V*" 2>/dev/null | head -1 | xargs -r dirname)
M14=/scratch/video_modelos/Wan2.2-T2V-A14B-Diffusers
echo "5B=$M5"; echo "A14B=$M14"; ls $M14 | head

mkdir -p /root/video_teste; cp /root/teste_wan.py /root/video_teste/
cd /root/video_teste
nohup bash -c "
  export HF_HOME=/scratch/hf TMPDIR=/scratch/tmp PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
  echo INICIO_5B \$(date +%H:%M); $PY -I teste_wan.py Wan2.2-TI2V-5B '$M5' /root/video_teste/caes_5B.mp4 2>&1 | grep -vE 'it/s|s/it' | tail -15
  echo INICIO_A14B \$(date +%H:%M); $PY -I teste_wan.py Wan2.2-T2V-A14B '$M14' /root/video_teste/caes_A14B.mp4 2>&1 | grep -vE 'it/s|s/it' | tail -15
  ls -la /root/video_teste/*.mp4; echo FIM_TESTE \$(date +%H:%M)
" > /root/video_teste/teste.log 2>&1 &
sleep 5; echo "lançado pid $!"; cat /root/video_teste/teste.log
