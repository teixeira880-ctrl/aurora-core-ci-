#!/bin/bash
# Anuncia aurora-image/aurora-video em /v1/models e /v1/capabilities. Backup, regressão 24/24 obrigatória, reversão automática.
set -u
D=/opt/aurora/core/aurora_unified; T=$(date +%Y%m%d%H%M); B=/root/backup_anuncio_$T
mkdir -p $B && cp $D/app.py $B/ && echo "backup em $B"
while systemctl is-active --quiet aurora-noturno.service; do echo "ciclo noturno a correr, espero"; sleep 60; done
/opt/aurora/venv/bin/python3 /root/aplicar_anuncio.py $D || { echo FALHA_APLICAR; cp $B/app.py $D/; exit 1; }
/opt/aurora/venv/bin/python3 -m py_compile $D/app.py || { echo FALHA_SINTAXE; cp $B/app.py $D/; exit 1; }
systemctl restart aurora-gateway; sleep 8
cd $D && set -a && . /etc/aurora/aurora.env && set +a && /opt/aurora/venv/bin/python3 - <<'P'
import json, urllib.request, keystore
tok, kid = keystore.create("teste-anuncio", ["chat"], 30)
try:
    for u in ("/v1/models", "/v1/capabilities"):
        d = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8790" + u, headers={"Authorization": "Bearer " + tok}), timeout=30))
        print(u, [m["id"] for m in d["data"]] if "data" in d else {"imagens": d.get("imagens"), "videos": d.get("videos")})
finally: keystore.revoke(kid)
P
R=$(bash /root/reg_check4.sh 2>&1); echo "$R" | grep -E "[0-9]+ */ *24|FALH|FAIL" | tail -3
if echo "$R" | grep -qE "24 */ *24"; then echo "== REGRESSAO_OK"
else echo "== REGRESSAO_FALHOU: reverter"; cp $B/app.py $D/; systemctl restart aurora-gateway; sleep 8; bash /root/reg_check4.sh 2>&1 | grep -E "[0-9]+ */ *24" | tail -1; fi
