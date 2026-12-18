#!/bin/bash
cd /opt/aurora/core/aurora_unified && set -a && . /etc/aurora/aurora.env && set +a
export BANCO_KEY=$(/opt/aurora/venv/bin/python -c "import keystore,config;k,i=keystore.create(label='teste-racioc-temp',scopes=[s for s in config.SCOPES if s in ('chat','inference','models')],rate_chat=60);open('/root/.racioc_kid','w').write(i);print(k)")
for m in aurora-pro aurora-fast; do /opt/aurora/venv/bin/python /root/banco_raciocinio.py $m; done
/opt/aurora/venv/bin/python -c "import keystore;keystore.revoke(open('/root/.racioc_kid').read().strip())"; rm -f /root/.racioc_kid
