#!/bin/bash
# Voz humana para os vídeos: Piper (MIT/GPL conforme a versão) + vozes pt_PT, fr_FR, es_ES, en_US em /opt/aurora-voz.
V=/opt/aurora-voz; H=https://huggingface.co/rhasspy/piper-voices/resolve/main
exec > /root/voz.log 2>&1
set -x
mkdir -p $V/vozes
[ -x $V/venv/bin/python ] || python3 -m venv $V/venv
$V/venv/bin/pip install -q "piper-tts==1.2.0" || $V/venv/bin/pip install -q piper-tts
cp /root/voz/falar.py $V/falar.py
baixar(){ curl -fsSL -o $V/vozes/$1.onnx "$H/$2.onnx" && curl -fsSL -o $V/vozes/$1.onnx.json "$H/$2.onnx.json"; }
baixar pt "pt/pt_PT/tug%C3%A3o/medium/pt_PT-tug%C3%A3o-medium"
baixar fr "fr/fr_FR/siwis/medium/fr_FR-siwis-medium"
baixar es "es/es_ES/davefx/medium/es_ES-davefx-medium"
baixar en "en/en_US/lessac/medium/en_US-lessac-medium"
ls -la $V/vozes
echo "Marta, não desesperes a corrigir os testes." | $V/venv/bin/python $V/falar.py $V/vozes/pt.onnx /tmp/teste_voz.wav 1.0 || { echo ESTADO=ERRO; exit 1; }
ffprobe -v error -show_entries format=duration -of csv=p=0 /tmp/teste_voz.wav
set +x
echo ESTADO=PRONTO
