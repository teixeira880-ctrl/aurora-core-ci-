#!/bin/bash
set -u
D=/opt/aurora/core/aurora_unified; B=/root/backup_sandbox_$(date +%Y%m%d%H%M); mkdir -p $B && cp $D/app.py $B/ && echo "backup $B"
command -v bwrap >/dev/null || DEBIAN_FRONTEND=noninteractive apt-get install -y -q bubblewrap >/dev/null 2>&1; bwrap --version
if [ ! -x /opt/aurora-sandbox/venv/bin/python ]; then
  python3 -m venv /opt/aurora-sandbox/venv && PIP_CACHE_DIR=/scratch/pipcache /opt/aurora-sandbox/venv/bin/pip install -q numpy sympy pandas scipy matplotlib openpyxl
fi
chmod -R a+rX /opt/aurora-sandbox
cp /root/sandbox.py $D/sandbox.py
/opt/aurora/venv/bin/python3 /root/aplicar_sandbox.py $D && /opt/aurora/venv/bin/python3 -m py_compile $D/app.py $D/sandbox.py || { cp $B/app.py $D/; rm -f $D/sandbox.py; echo FALHA; exit 1; }
# testes da sandbox antes de ligar ao gateway
cd $D && /opt/aurora/venv/bin/python3 - <<'P'
import sandbox, json
def t(nome, cod, tempo=20):
    r = sandbox.correr(cod, tempo); print("%-22s exit=%s %5dms | %s | %s" % (nome, r["exit_code"], r["ms"], r["stdout"].strip()[:90].replace("\n", " / "), r["stderr"].strip().splitlines()[-1][:90] if r["stderr"].strip() else ""))
    return r
t("conta", "import math; print(round(math.pi*0.3**2*3.5, 4), 'm3')")
t("sympy", "import sympy as s; x=s.symbols('x'); print(s.solve(x**2-5*x+6, x))")
t("rede bloqueada", "import urllib.request\ntry: urllib.request.urlopen('https://example.com', timeout=5); print('REDE ABERTA')\nexcept Exception as e: print('sem rede:', type(e).__name__)")
t("ler segredos", "import os\nfor p in ('/etc/aurora/aurora.env','/root/.ssh','/var/lib/aurora/data/keys.json','/opt/aurora'):\n    print(p, 'VISIVEL' if os.path.exists(p) else 'invisivel')")
t("escrever sistema", "open('/usr/x','w')")
t("ciclo infinito", "while True: pass", 3)
r = t("grafico", "import matplotlib.pyplot as plt\nplt.plot([0,1,2],[0,1,4]); plt.savefig('grafico.png'); print('ok')")
print("ficheiros:", [(f["name"], f["bytes"]) for f in r["files"]])
P
systemctl restart aurora-gateway; sleep 8
cd $D && set -a && . /etc/aurora/aurora.env && set +a && /opt/aurora/venv/bin/python3 - <<'P'
import json, urllib.request, keystore
tok, kid = keystore.create("teste-sandbox", ["orchestrate"], 30)
try:
    r = urllib.request.Request("http://127.0.0.1:8790/v1/aurora/code", json.dumps({"code": "print(sum(range(101)))"}).encode(), {"Content-Type": "application/json", "Authorization": "Bearer " + tok})
    d = json.load(urllib.request.urlopen(r, timeout=60)); print("gateway /v1/aurora/code:", d["stdout"].strip(), "exit", d["exit_code"], d["ms"], "ms")
finally: keystore.revoke(kid)
P
R=$(bash /root/reg_check4.sh 2>&1); echo "$R" | grep -E "[0-9]+ */ *24" | tail -1
if echo "$R" | grep -qE "24 */ *24"; then echo "== REGRESSAO_OK"; else echo "== REGRESSAO_FALHOU: reverter"; cp $B/app.py $D/; rm -f $D/sandbox.py; systemctl restart aurora-gateway; sleep 8; bash /root/reg_check4.sh 2>&1 | grep -E "[0-9]+ */ *24" | tail -1; fi
