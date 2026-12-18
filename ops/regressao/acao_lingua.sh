#!/bin/bash
# Normaliza a linha ACAO (campo "tipo") e deteta a língua dos cumprimentos curtos; regressão pelo gateway antes/depois.
exec > /root/acao_lingua.log 2>&1
C=/opt/aurora/core/aurora_unified; R=/root/regressao
cp /root/reg/regressao.py $R/regressao.py
export AUA_REG_SISTEMA="$(python3 - <<'PY'
import glob, json
reg = [json.loads(l) for f in sorted(glob.glob("/var/lib/aurora/data/destilacao/*.jsonl")) for l in open(f)]
s = reg[0]["messages"][0]["content"]; i = s.find("envie/abra."); print(s[:i + len("envie/abra.")] if i > 0 else s)
PY
)"
for f in config.py kb.py orchestrator.py; do cp -p $C/$f $C/$f.antes_acao; done
repor(){ for f in config.py kb.py orchestrator.py; do cp -p $C/$f.antes_acao $C/$f; done; systemctl restart aurora-gateway; sleep 6; }
/opt/aurora/venv/bin/python - <<'PY' || { echo "ERRO: código diferente — nada alterado"; repor; echo ESTADO=ERRO; exit 1; }
import json
C = "/opt/aurora/core/aurora_unified/"
for f, pares in json.load(open("/root/reg/pares_acao.json")).items():
    s = open(C + f).read()
    for a, b in pares:
        if b in s: continue
        assert s.count(a) == 1, f + ": " + a[:60]
        s = s.replace(a, b)
    open(C + f, "w").write(s); print("alterado", f)
PY
/opt/aurora/venv/bin/python -m py_compile $C/config.py $C/kb.py $C/orchestrator.py || { repor; echo ESTADO=ERRO; exit 1; }
systemctl restart aurora-gateway; sleep 6; echo "gateway $(systemctl is-active aurora-gateway)"
echo "== regressão depois da correção"; python3 $R/regressao.py $R/acao.json | tail -28
python3 - <<'PY'
import json
a = {c["pergunta"]: c["passou"] for c in json.load(open("/root/regressao/atual.json"))["casos"]}
b = {c["pergunta"]: c["passou"] for c in json.load(open("/root/regressao/acao.json"))["casos"]}
reg = [p for p in a if a[p] and not b.get(p)]; novo = [p for p in a if not a[p] and b.get(p)]
print("antes %d/%d | depois %d/%d | corrigidos: %s | regressões: %s" % (sum(a.values()), len(a), sum(b.values()), len(b), novo, reg or "nenhuma"))
open("/root/regressao/decisao_acao.txt", "w").write("FICA" if not reg else "VOLTA")
PY
if [ "$(cat $R/decisao_acao.txt)" = "FICA" ]; then echo "DECISÃO: correção fica"; else echo "DECISÃO: regressão — reponho"; repor; fi
echo ESTADO=PRONTO
