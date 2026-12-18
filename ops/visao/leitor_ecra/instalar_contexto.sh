#!/bin/bash
set -u
D=/opt/aurora/core/aurora_unified; B=/root/backup_contexto_$(date +%Y%m%d%H%M); mkdir -p $B && cp $D/orchestrator.py $B/
/opt/aurora/venv/bin/python3 /root/aplicar_contexto_curto.py $D && /opt/aurora/venv/bin/python3 -m py_compile $D/orchestrator.py || { cp $B/orchestrator.py $D/; echo FALHA; exit 1; }
systemctl restart aurora-gateway; sleep 8
cd $D && set -a && . /etc/aurora/aurora.env && set +a && /opt/aurora/venv/bin/python3 - <<'P'
import base64, json, urllib.request, keystore
tok, kid = keystore.create("teste-contexto", ["orchestrate", "documents", "chat", "files"], 30)
try:
    pdf = base64.b64encode(open("/root/vis/digitalizado.pdf", "rb").read()).decode()
    for q in ("Qual é o total do auto de medição?", "Quantos kg de aço A500 foram medidos e a que preço unitário?"):
        r = urllib.request.Request("http://127.0.0.1:8790/v1/aurora/run", json.dumps({"input": q, "files": [{"data_base64": pdf, "filename": "auto7.pdf"}]}).encode(), {"Content-Type": "application/json", "Authorization": "Bearer " + tok})
        d = json.load(urllib.request.urlopen(r, timeout=400))
        print("P:", q, "\n R:", (d.get("answer") or "")[:300].replace("\n", " "), "| estado:", d.get("status"), "| limites:", [x for x in d.get("limitations") or [] if "OCR" in x])
finally: keystore.revoke(kid)
P
R=$(bash /root/reg_check4.sh 2>&1); echo "$R" | grep -E "[0-9]+ */ *24" | tail -1
if echo "$R" | grep -qE "24 */ *24"; then echo "== REGRESSAO_OK"; else echo "== REGRESSAO_FALHOU: reverter"; cp $B/orchestrator.py $D/; systemctl restart aurora-gateway; sleep 8; bash /root/reg_check4.sh 2>&1 | grep -E "[0-9]+ */ *24" | tail -1; fi
