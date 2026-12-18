#!/bin/bash
# diz onde a Aurora procura as credenciais APS e cria a pasta (sem ler nem mostrar credenciais)
cd /opt/aurora/core/aurora_unified && set -a && . /etc/aurora/aurora.env && set +a && /opt/aurora/venv/bin/python -c "
import aps_md; p=aps_md.CRED_FILE; p.parent.mkdir(parents=True, exist_ok=True); import os; os.chmod(p.parent,0o700); print(p)" 2>&1 | tail -2
