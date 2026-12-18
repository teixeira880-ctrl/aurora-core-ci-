#!/bin/bash
# Instala: motivo dos erros no registo de uso + limite da chave do telemóvel 10 -> 60/min.
# Backup, regressão 24/24 obrigatória, reversão automática se falhar.
set -u
D=/opt/aurora/core/aurora_unified; T=$(date +%Y%m%d%H%M); B=/root/backup_erros400_$T
mkdir -p $B && cp $D/app.py $D/usage.py $B/ && cp /var/lib/aurora/data/keys.json $B/keys.json
echo "backup em $B"
while systemctl is-active --quiet aurora-noturno.service; do echo "ciclo noturno a correr, espero"; sleep 60; done
/opt/aurora/venv/bin/python3 /root/aplicar_erros400.py $D || { echo FALHA_APLICAR; cp $B/app.py $B/usage.py $D/; exit 1; }
/opt/aurora/venv/bin/python3 -m py_compile $D/app.py $D/usage.py || { echo FALHA_SINTAXE; cp $B/app.py $B/usage.py $D/; exit 1; }
cd $D && set -a && . /etc/aurora/aurora.env && set +a && /opt/aurora/venv/bin/python3 -c "
import keystore
r = keystore.update('21086185cbf7', actor='claude-erros400', rate_chat=60)
print('chave telemovel-android rate_chat ->', (r or {}).get('rate_chat') if isinstance(r, dict) else 'ok')
" || echo "AVISO: não mudei o limite"
systemctl restart aurora-gateway; sleep 8
# aquecer e testar um 400 de propósito (JSON inválido) para ver o motivo no registo
curl -s -o /dev/null -w "teste 400: %{http_code}\n" -X POST http://127.0.0.1:8790/v1/aurora/run -H "Authorization: Bearer x" -d '{' || true
R=$(bash /root/reg_check4.sh 2>&1); echo "$R" | grep -E "[0-9]+ */ *24|FALH|FAIL" | tail -3
if echo "$R" | grep -qE "24 */ *24"; then
  echo "== REGRESSAO_OK"
  tail -3 /var/lib/aurora/data/usage/usage-$(date -u +%F).jsonl | cut -c1-220
else
  echo "== REGRESSAO_FALHOU: reverter"; cp $B/app.py $B/usage.py $D/; cp $B/keys.json /var/lib/aurora/data/keys.json
  systemctl restart aurora-gateway; sleep 8; bash /root/reg_check4.sh 2>&1 | grep -E "[0-9]+ */ *24" | tail -1
fi
