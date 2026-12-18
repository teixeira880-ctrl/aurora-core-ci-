#!/bin/bash
cd /opt/aurora/core/aurora_unified && set -a && . /etc/aurora/aurora.env && set +a
F=$(/opt/aurora/venv/bin/python -c "import aps_md;print(aps_md.CRED_FILE)" 2>/dev/null | tail -1)
chown root:root "$F" 2>/dev/null; chmod 600 "$F"; ls -l "$F" | awk '{print $1, $5, "bytes"}'
/opt/aurora/venv/bin/python - <<'PY'
import asyncio, aps_md
print("APS_CONFIGURADO:", aps_md.configured())
try:
    t = asyncio.run(aps_md.token()); print("APS_TOKEN:", "OK" if t else "VAZIO")
except Exception as e: print("APS_TOKEN: FALHOU", type(e).__name__, str(e)[:120])
PY
systemctl restart aurora-worker aurora-gateway; sleep 6
echo "gateway HTTP $(curl -s -o /dev/null -w '%{http_code}' -m 3 localhost:8790/health)"
