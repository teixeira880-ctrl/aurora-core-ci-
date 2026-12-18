#!/bin/bash
cd /scratch/styletts2/StyleTTS2 || exit 1
V=/scratch/styletts2/venv/bin; ls $V/python >/dev/null || V=$(dirname $(ls /scratch/styletts2/*/bin/python | head -1))
REF=$(ls -S /scratch/styletts2/data/wavs/*.wav | sed -n 200p)   # uma frase de duração média
echo "referência: $(basename $REF)"
export TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD=1
$V/python /root/falar_sofia.py /scratch/styletts2/Models/Sofia/epoch_2nd_00024.pth "$REF" /root/sofia_amostras \
  "Olá, eu sou a Aurora. Em que posso ajudar na sua obra hoje?" \
  "O orçamento da remodelação da cozinha está pronto: são quatro mil e trezentos euros, com IVA incluído." \
  "Atenção: a laje do segundo piso ainda não tem a cofragem retirada. Não carreguem material até amanhã." 2>&1 | grep -vE "Warning|warn|deprecat" | tail -6
cd /root/sofia_amostras && for f in sofia_*.wav; do ffmpeg -v error -y -i $f -b:a 96k ${f%.wav}.mp3; done; ls -la /root/sofia_amostras
