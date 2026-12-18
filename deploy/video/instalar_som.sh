#!/bin/bash
# Instala o MMAudio (som a partir do vídeo). Código MIT; pesos CC-BY-NC 4.0 → só para uso NÃO comercial.
# Corre em segundo plano; registo em /root/instalar_som.log
exec > /root/instalar_som.log 2>&1
set -x
D=/opt/aurora-audio; mkdir -p $D
[ -d $D/MMAudio/.git ] || git clone -q https://github.com/hkchengrex/MMAudio.git $D/MMAudio || { echo ESTADO=FALHOU; exit 1; }
[ -x $D/venv/bin/python ] || python3 -m venv $D/venv
$D/venv/bin/pip install -q --upgrade pip
cd $D/MMAudio && $D/venv/bin/pip install -q -e . || { echo ESTADO=FALHOU; exit 1; }
# torch, torchvision e torchaudio têm de ser da mesma versão (senão: «Could not load libtorchaudio.so»)
V=$($D/venv/bin/python -c "import torch;print(torch.__version__.split('+')[0])")
$D/venv/bin/pip install -q "torch==$V" torchvision "torchaudio==$V" || $D/venv/bin/pip install -q --upgrade torch torchvision torchaudio || { echo ESTADO=FALHOU; exit 1; }
$D/venv/bin/python -c "import torch, torchaudio; print('torch', torch.__version__, 'torchaudio', torchaudio.__version__, 'cuda', torch.cuda.is_available())"
echo "== teste (descarrega os pesos na 1.ª vez)"
V=$(ls -t /var/lib/aurora-video/*.mp4 2>/dev/null | head -1)
[ -n "$V" ] || { echo "sem vídeo para testar"; echo ESTADO=INSTALADO_SEM_TESTE; exit 0; }
rm -rf /root/som_teste; mkdir -p /root/som_teste
t0=$(date +%s)
$D/venv/bin/python demo.py --video "$V" --prompt "car engine revving, tires screeching, wind" --duration 8 --output /root/som_teste
echo "tempo: $(( $(date +%s)-t0 )) s"; ls -la /root/som_teste
ls /root/som_teste/*.mp4 >/dev/null 2>&1 && echo ESTADO=PRONTO || echo ESTADO=FALHOU
