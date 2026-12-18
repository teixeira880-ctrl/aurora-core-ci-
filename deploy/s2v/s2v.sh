#!/bin/bash
# Boca a mexer com a fala: Wan2.2-S2V-14B (Apache-2.0; imagem + áudio -> vídeo com sincronização labial).
# Instala já (só disco e rede); o teste do cão só corre depois de a ronda da noite acabar, com a GPU livre.
S=/opt/aurora-s2v; LOG=/root/s2v.log
exec > $LOG 2>&1
( while true; do touch /var/lib/aurora/data/usage/instalacao.jsonl; sleep 120; done ) & VIVO=$!; trap "kill $VIVO" EXIT
echo "== 1. disco $(date -u)"; df -h / | tail -1
LIVRE=$(df --output=avail -BG / | tail -1 | tr -dc 0-9)
[ "$LIVRE" -ge 75 ] || { echo "ERRO: só ${LIVRE} GB livres (preciso de 75) — nada descarregado"; echo ESTADO=ERRO_DISCO; exit 1; }
cp /root/s2v/servico_video.py /opt/aurora-video/servico_video.py && systemctl restart aurora-video
mkdir -p $S && cd $S
echo "== 2. código e dependências"
[ -d Wan2.2 ] || git clone -q https://github.com/Wan-Video/Wan2.2.git
[ -x venv/bin/python ] || python3 -m venv venv
venv/bin/pip install -q --upgrade pip
grep -v -i "flash_attn" Wan2.2/requirements.txt > req.txt
venv/bin/pip install -q -r req.txt || { echo ESTADO=ERRO_PIP; exit 1; }
venv/bin/pip install -q librosa soundfile decord peft "huggingface_hub[cli]" 2>&1 | tail -2
venv/bin/python -c "import torch; print('torch', torch.__version__, torch.cuda.is_available())"
echo "== 3. pesos (Wan-AI/Wan2.2-S2V-14B)"
venv/bin/huggingface-cli download Wan-AI/Wan2.2-S2V-14B --local-dir $S/ckpt 2>&1 | tail -2 || { echo ESTADO=ERRO_DOWNLOAD; exit 1; }
du -sh $S/ckpt; df -h / | tail -1
echo "== 4. à espera do fim da ronda $(date -u)"
while systemctl is-active --quiet aurora-noite.service; do sleep 60; done
echo "ronda terminada $(date -u)"
echo "== 5. teste do cão"
ID=125ed31f24c14215825a8907e40dc795; F=/var/lib/aurora-video/$ID.mp4.original; [ -f $F ] || F=/var/lib/aurora-video/$ID.mp4
ffmpeg -y -loglevel error -ss 0.5 -i $F -frames:v 1 /tmp/cao.png
cd /opt/aurora-video && ./venv/bin/python -c "
import sys; sys.path.insert(0,'/opt/aurora-video'); import servico_video as s
print('fala:', s.audio_fala('Marta... não desesperes... a corrigir os testes, por favor...','pt',True,'/tmp/cao_fala.wav'))" 2>&1 | grep -v Warning | tail -1
for m in $(curl -s http://127.0.0.1:11434/api/ps | python3 -c 'import json,sys; print(" ".join(x["name"] for x in json.load(sys.stdin).get("models",[])))'); do
  curl -s http://127.0.0.1:11434/api/generate -d "{\"model\":\"$m\",\"keep_alive\":0}" >/dev/null; done
curl -s -m 10 -X POST http://127.0.0.1:8794/libertar; echo; sleep 5; nvidia-smi --query-gpu=memory.used --format=csv,noheader
cd $S/Wan2.2 && T0=$(date +%s)
timeout 3600 $S/venv/bin/python generate.py --task s2v-14B --size 1024*704 --ckpt_dir $S/ckpt --offload_model True --convert_model_dtype \
  --prompt "A small fluffy dog with floppy ears sits among piles of books and scattered glasses on a wooden floor, talking to the camera like a person, its mouth moving clearly with every word, sad pleading expression, calm and desperate, cinematic, realistic" \
  --image /tmp/cao.png --audio /tmp/cao_fala.wav --save_file /root/cao_s2v.mp4 2>&1 | grep -v -i warn | tail -15
echo "tempo: $(( $(date +%s) - T0 )) s"
ls -la /root/cao_s2v.mp4 && ffprobe -v error -show_entries stream=codec_type,duration -of compact /root/cao_s2v.mp4
# se o vídeo sair sem som, junta a fala
if ! ffprobe -v error -select_streams a -show_entries stream=index -of csv=p=0 /root/cao_s2v.mp4 | grep -q .; then
  ffmpeg -y -loglevel error -i /root/cao_s2v.mp4 -i /tmp/cao_fala.wav -map 0:v -map 1:a -c:v copy -c:a aac -shortest /root/cao_s2v_som.mp4 && mv /root/cao_s2v_som.mp4 /root/cao_s2v.mp4; fi
echo "== 6. modelos de conversa de volta"
for m in $(grep -E '^(CORE_PRO_MODEL|CORE_FAST_MODEL)=' /etc/aurora/aurora.env | cut -d= -f2); do
  curl -s -m 300 http://127.0.0.1:11434/api/generate -d "{\"model\":\"$m\",\"prompt\":\"ok\",\"keep_alive\":-1,\"options\":{\"num_predict\":1}}" >/dev/null; done
ollama ps
[ -s /root/cao_s2v.mp4 ] && echo ESTADO=PRONTO || echo ESTADO=ERRO_TESTE
