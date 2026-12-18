#!/bin/bash
set -u
D=/opt/aurora/core/aurora_unified; B=/root/backup_contas_$(date +%Y%m%d%H%M); mkdir -p $B && cp $D/orchestrator.py $B/ && echo "backup $B"
while systemctl is-active --quiet aurora-noturno.service; do echo "ciclo noturno a correr, espero"; sleep 60; done
/opt/aurora/venv/bin/python3 /root/aplicar_contas.py $D && /opt/aurora/venv/bin/python3 -m py_compile $D/orchestrator.py || { cp $B/orchestrator.py $D/; echo FALHA; exit 1; }
systemctl restart aurora-gateway; sleep 8
cd $D && set -a && . /etc/aurora/aurora.env && set +a && /opt/aurora/venv/bin/python3 - <<'P'
import json, urllib.request, keystore
tok, kid = keystore.create("teste-contas", ["orchestrate", "chat", "calc"], 30)
try:
    for q in ("Quanto é 23% de 1840 euros?", "Calcula a prestação mensal de um empréstimo de 150000 euros a 3,5% ao ano durante 30 anos.",
              "Qual a média de 12, 15 e 18 dias?", "Preciso do volume de betão de uma laje de 240 m2 com espessura 18 cm e 7% de desperdício"):
        r = urllib.request.Request("http://127.0.0.1:8790/v1/aurora/run", json.dumps({"input": q}).encode(), {"Content-Type": "application/json", "Authorization": "Bearer " + tok})
        d = json.load(urllib.request.urlopen(r, timeout=300))
        print("P:", q, "\n  plano:", d.get("plan"), "| motores:", d.get("engines_used"))
        print("  R:", (d.get("answer") or "")[:260].replace("\n", " "))
        if d.get("codigo"): print("  saída:", d["codigo"]["saida"].strip()[:200].replace("\n", " / "))
        print("  limites:", [x for x in d.get("limitations") or [] if "código" in x])
finally: keystore.revoke(kid)
P
R=$(bash /root/reg_check4.sh 2>&1); echo "$R" | grep -E "[0-9]+ */ *24" | tail -1
if echo "$R" | grep -qE "24 */ *24"; then echo "== REGRESSAO_OK"; else echo "$R" | grep -iE "falh|fail" | head -5; echo "== REGRESSAO_FALHOU: reverter"; cp $B/orchestrator.py $D/; systemctl restart aurora-gateway; sleep 8; bash /root/reg_check4.sh 2>&1 | grep -E "[0-9]+ */ *24" | tail -1; fi
