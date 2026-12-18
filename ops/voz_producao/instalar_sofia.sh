#!/bin/bash
# Instala a voz Sofia (StyleTTS2) como serviço permanente e liga-a ao TTS em português. Piper fica como reserva.
# Backup, regressão 24/24 obrigatória, reversão automática se falhar.
set -u
S=/scratch/styletts2; O=/opt/aurora-sofia; D=/opt/aurora/core/aurora_unified; T=$(date +%Y%m%d%H%M); B=/root/backup_sofia_$T
[ -f $S/Models/Sofia/epoch_2nd_00024.pth ] || { echo FALHA_SEM_CHECKPOINT; exit 1; }
ss -ltn | grep -q ':8798 ' && { echo FALHA_PORTA_8798_OCUPADA; exit 1; }
mkdir -p $B && cp $D/extras.py $B/ && echo "backup em $B"
mkdir -p $O/modelo
[ -d $O/StyleTTS2 ] || cp -a $S/StyleTTS2 $O/
[ -x $O/venv/bin/python ] || cp -a $S/venv $O/venv
cp $S/Models/Sofia/epoch_2nd_00024.pth $O/modelo/sofia.pth
cp $S/config_sofia.yml $O/modelo/config.yml
REF=$(ls -S $S/data/wavs/*.wav | sed -n 200p); cp "$REF" $O/modelo/ref.wav
cp /root/servico_sofia.py $O/; du -sh $O
cat > /etc/systemd/system/aurora-sofia.service <<'U'
[Unit]
Description=Aurora voz Sofia (StyleTTS2) 127.0.0.1:8798
After=network.target
[Service]
WorkingDirectory=/opt/aurora-sofia/StyleTTS2
Environment=TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD=1 SOFIA_DIR=/opt/aurora-sofia/modelo PYTHONUNBUFFERED=1
ExecStart=/opt/aurora-sofia/venv/bin/python /opt/aurora-sofia/servico_sofia.py
Restart=always
RestartSec=10
[Install]
WantedBy=multi-user.target
U
systemctl daemon-reload; systemctl enable --now aurora-sofia
for i in $(seq 36); do curl -sf -m 3 http://127.0.0.1:8798/estado >/dev/null && break; sleep 5; done
if ! curl -sf -m 3 http://127.0.0.1:8798/estado >/dev/null; then
  echo "FALHA_SOFIA: nada mudou na produção"; journalctl -u aurora-sofia -n 25 --no-pager | cut -c1-250
  systemctl disable --now aurora-sofia; exit 1
fi
curl -s -m 120 -X POST http://127.0.0.1:8798/falar -H "Content-Type: application/json" \
  -d '{"texto":"Olá, eu sou a Aurora. O orçamento da remodelação da cozinha está pronto: são quatro mil e trezentos euros, com IVA incluído."}' -o /root/sofia_teste.wav -w "teste direto: %{http_code}, %{size_download} bytes em %{time_total} s\n"
nvidia-smi --query-gpu=memory.used --format=csv,noheader
while systemctl is-active --quiet aurora-noturno.service; do echo "ciclo noturno a correr, espero"; sleep 60; done
/opt/aurora/venv/bin/python3 /root/aplicar_sofia.py $D || { echo FALHA_APLICAR; cp $B/extras.py $D/; exit 1; }
/opt/aurora/venv/bin/python3 -m py_compile $D/extras.py || { echo FALHA_SINTAXE; cp $B/extras.py $D/; exit 1; }
systemctl restart aurora-gateway; sleep 8
cd $D && set -a && . /etc/aurora/aurora.env && set +a && /opt/aurora/venv/bin/python3 -c "
import asyncio, base64, extras
r = asyncio.run(extras.tts('Bom dia! A betonagem da laje está marcada para quinta-feira às oito da manhã.', 'pt'))
print('tts gateway:', r and r['formato'], r and len(r['base64']))
open('/root/sofia_final.' + (r['formato'] if r else 'x'), 'wb').write(base64.b64decode(r['base64']) if r else b'')
"
curl -s http://127.0.0.1:8798/estado; echo
R=$(bash /root/reg_check4.sh 2>&1); echo "$R" | grep -E "[0-9]+ */ *24|FALH|FAIL" | tail -3
if echo "$R" | grep -qE "24 */ *24"; then
  echo "== REGRESSAO_OK"
else
  echo "== REGRESSAO_FALHOU: reverter"; cp $B/extras.py $D/; systemctl disable --now aurora-sofia
  systemctl restart aurora-gateway; sleep 8; bash /root/reg_check4.sh 2>&1 | grep -E "[0-9]+ */ *24" | tail -1
fi
