#!/bin/bash
# Aprendizagem com os pedidos reais da API. Volta atrás sozinho se algo falhar.
U=/opt/aurora/core/aurora_unified; PY=/opt/aurora/venv/bin/python; T=$(date +%Y%m%d%H%M)
echo "== $(date) instalar aprender_api"
cp $U/app.py $U/app.py.antes_aprender_$T
cp /root/aprender_api.py $U/aprender_api.py
$PY /root/aplicar_aprender.py || { echo ERRO_PATCH; exit 1; }
cd /opt/aurora/core && $PY -m py_compile aurora_unified/app.py aurora_unified/aprender_api.py || { cp $U/app.py.antes_aprender_$T $U/app.py; echo ERRO_COMPILA_REVERTIDO; exit 1; }
volta(){ cp $U/app.py.antes_aprender_$T $U/app.py; systemctl restart aurora-gateway; echo "REVERTIDO: $*"; exit 1; }
systemctl restart aurora-gateway; sleep 6
vivo(){ c=$(curl -s -o /dev/null -w '%{http_code}' -m 3 localhost:8790/health); [ "$c" = 200 ] || [ "$c" = 401 ]; }
for i in 1 2 3 4 5 6 7 8; do vivo && break; sleep 3; done
vivo || volta "gateway não arrancou"
echo "gateway: ok"
# teste real com chave temporária (revogada no fim; o registo de teste é apagado)
set -a; . /etc/aurora/aurora.env; set +a   # mesmo ambiente do gateway (sem imprimir nada)
cd $U && $PY - <<'PY' || volta "teste de gravação falhou"
import json, os, glob, time, urllib.request, keystore
tok, kid = keystore.create("teste-aprender", ["chat"], 10)
try:
    b = json.dumps({"model": "aurora-pro", "messages": [{"role": "user", "content": "Teste de aprendizagem: quanto é 7 vezes 8? O meu email é a@b.pt"}], "max_tokens": 400}).encode()
    r = urllib.request.Request("http://127.0.0.1:8790/v1/chat/completions", b, {"Content-Type": "application/json", "Authorization": "Bearer " + tok})
    with urllib.request.urlopen(r, timeout=240) as f: print("resposta:", json.loads(f.read())["choices"][0]["message"]["content"][:80].replace("\n", " "))
    achou = 0
    for f in glob.glob("/var/lib/aurora/data/destilacao/api-*.jsonl") + glob.glob("/var/lib/aurora/data/exame_real/api-*.jsonl"):
        L = open(f, encoding="utf-8").read().splitlines(); fica = [l for l in L if ("api:" + kid) not in l]
        for l in L:
            if ("api:" + kid) in l: achou += 1; print("registo:", "[email]" in l and "a@b.pt" not in l and "email limpo" or "EMAIL NAO LIMPO", os.path.basename(os.path.dirname(f)))
        open(f, "w", encoding="utf-8").write("".join(x + "\n" for x in fica))
    print("APRENDER_TESTE:", "PASSOU" if achou == 1 else "FALHOU (%d registos)" % achou)
    assert achou == 1
finally:
    keystore.revoke(kid) if hasattr(keystore, "revoke") else None
PY
echo "== regressão"
T0=$(date +%s); bash /root/reg_check4.sh > /root/reg_aprender.txt 2>&1; T1=$(date +%s)
R=$(grep -oE "[0-9]+/[0-9]+" /root/reg_aprender.txt | tail -1); echo "regressão: $R"
# perguntas da regressão não podem virar treino nem exame
python3 - $T0 $T1 <<'PY'
import sys, glob, json
a, b = int(sys.argv[1]), int(sys.argv[2]); n = 0
for f in glob.glob("/var/lib/aurora/data/destilacao/api-*.jsonl") + glob.glob("/var/lib/aurora/data/exame_real/api-*.jsonl"):
    L = open(f, encoding="utf-8").read().splitlines(); fica = [l for l in L if not (a <= int(json.loads(l)["t"]) <= b + 5)]
    n += len(L) - len(fica); open(f, "w", encoding="utf-8").write("".join(x + "\n" for x in fica))
print("registos da regressão apagados:", n)
PY
if [ "$R" != "24/24" ]; then echo "-- falhas:"; grep -vE "^\s*(OK|ok|✓|PASS)" /root/reg_aprender.txt | tail -15 | cut -c1-300; fi
[ "$R" = "24/24" ] || volta "regressão $R"
echo "== $(date) FIM_APRENDER"
