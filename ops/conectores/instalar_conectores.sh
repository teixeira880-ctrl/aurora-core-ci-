#!/bin/bash
set -u
D=/opt/aurora/core/aurora_unified; B=/root/backup_conectores_$(date +%Y%m%d%H%M); mkdir -p $B && cp $D/orchestrator.py $D/app.py $B/ && echo "backup $B"
while systemctl is-active --quiet aurora-noturno.service; do echo "ciclo noturno a correr, espero"; sleep 60; done
cp /root/mcp_cliente.py $D/mcp_cliente.py
/opt/aurora/venv/bin/python3 /root/aplicar_conectores.py $D && /opt/aurora/venv/bin/python3 -m py_compile $D/orchestrator.py $D/app.py $D/mcp_cliente.py \
  || { echo FALHA_PATCH; cp $B/orchestrator.py $B/app.py $D/; rm -f $D/mcp_cliente.py; exit 1; }
systemctl restart aurora-gateway; sleep 8
cd $D && set -a && . /etc/aurora/aurora.env && set +a && /opt/aurora/venv/bin/python3 - <<'P'
import json, urllib.request, urllib.error, keystore
tok, kid = keystore.create("teste-conectores", ["orchestrate", "chat"], 30)
H = {"Content-Type": "application/json", "Authorization": "Bearer " + tok}
def post(rota, d, t=300):
    try: return json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8790" + rota, json.dumps(d).encode(), H), timeout=t))
    except urllib.error.HTTPError as e: return {"http": e.code, "erro": e.read()[:300].decode("utf-8", "replace")}
try:
    d = post("/v1/aurora/mcp/test", {"url": "https://mcp.deepwiki.com/mcp"})
    print("teste DeepWiki:", d.get("server"), [t["name"] for t in d.get("tools", [])] or d)
    print("teste interno (tem de recusar):", post("/v1/aurora/mcp/test", {"url": "https://127.0.0.1:8790/v1"}).get("erro", "")[:140])
    print("teste http (tem de recusar):", post("/v1/aurora/mcp/test", {"url": "http://mcp.deepwiki.com/mcp"}).get("erro", "")[:140])
    d = post("/v1/aurora/run", {"input": "Usa o conector DeepWiki: em poucas frases, para que serve o repositório huggingface/diffusers?",
                                "options": {"conectores": [{"nome": "DeepWiki", "url": "https://mcp.deepwiki.com/mcp"}], "autorizacao": "auto"}})
    print("conversa com conector:", json.dumps(d.get("conector"), ensure_ascii=False), "| motores:", d.get("engines_used"))
    print("  resposta:", (d.get("answer") or str(d))[:400].replace("\n", " "))
    print("  limites:", [x for x in d.get("limitations") or [] if "onector" in x])
finally: keystore.revoke(kid)
P
R=$(bash /root/reg_check4.sh 2>&1); echo "$R" | grep -E "[0-9]+ */ *24" | tail -1
if echo "$R" | grep -qE "24 */ *24"; then echo "== REGRESSAO_OK"
else echo "== REGRESSAO_FALHOU: reverter"; cp $B/orchestrator.py $B/app.py $D/; rm -f $D/mcp_cliente.py; systemctl restart aurora-gateway; sleep 8; bash /root/reg_check4.sh 2>&1 | grep -E "[0-9]+ */ *24" | tail -1; fi
