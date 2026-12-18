#!/bin/bash
# visao_chat v2 (qwen4 + ferramentas + json_schema + OCR/leitor de plantas). Regressão 24/24 e testes; reversão automática.
set -u
PY=/opt/aurora/venv/bin/python; D=/opt/aurora/core/aurora_unified; T=$(date +%Y%m%d%H%M)
cp $D/visao_chat.py $D/visao_chat.py.v1_$T; cp /root/visao_chat_v2.py $D/visao_chat.py
volta(){ echo "REVERTER: $*"; cp $D/visao_chat.py.v1_$T $D/visao_chat.py; systemctl restart aurora-gateway; sleep 10; systemctl is-active aurora-gateway; echo FIM_VISAO2; exit 1; }
cd $D && $PY -m py_compile visao_chat.py || volta compilação
systemctl restart aurora-gateway; sleep 12
bash /root/reg_check4.sh > /root/reg_visao2.txt 2>&1; R=$(grep -oE "[0-9]+/[0-9]+" /root/reg_visao2.txt | tail -1); echo "regressão: $R"
[ "$R" = "24/24" ] || volta "regressão $R"
cd /root && $PY -W ignore /root/teste_visao2.py || volta "testes da visão"
echo VISAO2_OK; echo FIM_VISAO2
