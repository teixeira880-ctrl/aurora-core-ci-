#!/bin/bash
# Instala o ciclo noturno na GPU: scripts em /root/noturno_src, serviço + temporizador systemd às 00:00 (Europe/Paris).
set -e
S=/root/noturno_src; mkdir -p $S /root/noturno; cp /root/noturno_in/*.py /root/noturno_in/*.sh $S/
cat > /etc/systemd/system/aurora-noturno.service <<'U'
[Unit]
Description=Aurora - ciclo noturno de aprendizagem (troca só sem regressões)
After=ollama.service
[Service]
Type=oneshot
Environment=HOME=/root
ExecStart=/bin/bash /root/noturno_src/ciclo_noturno.sh
TimeoutStartSec=6h
U
cat > /etc/systemd/system/aurora-noturno.timer <<'U'
[Unit]
Description=Aurora - ciclo noturno às 00:00 (Paris)
[Timer]
OnCalendar=*-*-* 00:00:00 Europe/Paris
Persistent=false
[Install]
WantedBy=timers.target
U
systemctl daemon-reload; systemctl enable --now aurora-noturno.timer
systemctl disable --now aurora-noite.timer 2>/dev/null || true
echo "== teste rápido dos geradores (sem treino)"
cd /tmp && rm -rf nt && mkdir nt && cd nt && cp $S/*.py . && python3 motores_professor.py teste /tmp/nt/t.jsonl 20 && python3 motores_professor.py treino /tmp/nt/m.jsonl 20 1
python3 avaliar_parse.py /tmp/nt/t.jsonl aurora-4b | tail -1
for f in /root/destilacao_src/gerar_professor.py /root/destilacao_src/construir_mix_dest.py /root/treino_factual/merge_lora.py /root/treino_factual/avaliar_factos.py /root/regressao/regressao.py /root/regressao/.chave /root/aurora_sft/train.jsonl /root/aurora_f2/exame.jsonl /root/destilacao/teste.jsonl /root/train_aurora_lora.py; do
  [ -e $f ] && echo "ok  $f" || echo "FALTA $f"; done
df -h / | tail -1
systemctl list-timers aurora-noturno.timer --no-pager | head -3
echo INSTALADO
