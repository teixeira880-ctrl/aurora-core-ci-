#!/bin/bash
# Regressão pelo gateway com a aurora-4b atual, troca para a r3, repete; a r3 NUNCA fica em produção por si: se não houver regressão fica PENDENTE_APROVACAO (promover.sh).
exec > /root/trocar_r3.log 2>&1
export HOME=/root
R=/root/regressao; mkdir -p $R; cp /root/reg/regressao.py $R/
set -a; . /etc/aurora/aurora.env; set +a
[ -s $R/.chave ] || (cd /opt/aurora/core/aurora_unified && /opt/aurora/venv/bin/python $R/regressao.py --criar-chave)
export AUA_REG_SISTEMA="$(python3 - <<'PY'
import glob, json
reg = [json.loads(l) for f in sorted(glob.glob("/var/lib/aurora/data/destilacao/*.jsonl")) for l in open(f)]
s = reg[-1]["messages"][0]["content"]; i = s.find("envie/abra."); print(s[:i + len("envie/abra.")] if i > 0 else s)
PY
)"
recarregar(){ curl -s -m 300 http://127.0.0.1:11434/api/generate -d '{"model":"aurora-4b","prompt":"ok","keep_alive":-1,"options":{"num_predict":1}}' >/dev/null; }
echo "== 1. regressão com a aurora-4b atual"; python3 $R/regressao.py $R/atual.json | tail -30
. "$(cd "$(dirname "$0")" && pwd)/../noturno/decisao.sh" || { echo "ERRO: ops/noturno/decisao.sh em falta: nada foi trocado"; exit 1; }
DATA=$(date +%Y%m%d)
ollama rm "aurora-4b-antes-n$DATA" >/dev/null 2>&1; ollama cp aurora-4b "aurora-4b-antes-n$DATA" || { echo "ERRO: sem cópia de segurança: nada foi trocado"; exit 1; }
TROCADO=1; trap '[ -n "$TROCADO" ] && [ -z "$DECIDIDO" ] && reverter_noturno "$DATA"' EXIT
echo "== 2. troca para a r3"
curl -s http://127.0.0.1:11434/api/generate -d '{"model":"aurora-4b","keep_alive":0}' >/dev/null
ollama rm aurora-4b >/dev/null && ollama cp aurora-4b-r3 aurora-4b; recarregar
echo "== 3. regressão com a r3"; python3 $R/regressao.py $R/r3.json | tail -30
python3 - <<'PY'
import json, sys
a = {c["pergunta"]: c["passou"] for c in json.load(open("/root/regressao/atual.json"))["casos"]}
b = {c["pergunta"]: c["passou"] for c in json.load(open("/root/regressao/r3.json"))["casos"]}
reg = [p for p in a if a[p] and not b.get(p)]
print("atual %d/%d | r3 %d/%d | regressões da r3: %s" % (sum(a.values()), len(a), sum(b.values()), len(b), reg or "nenhuma"))
open("/root/regressao/decisao.txt", "w").write("FICA" if not reg else "VOLTA")
PY
# Decisão 7 do CEO (R19): este script já não deixa a r3 em produção. Reutiliza a decisão do ciclo noturno: a candidata é
# registada como aurora-4b-n$DATA, a aurora-4b anterior repõe-se SEMPRE e, se passou, fica PENDENTE_APROVACAO até uma
# pessoa correr ops/noturno/promover.sh AAAAMMDD <impressão>.
DATA=$(date +%Y%m%d); O=${NOTURNO_DIR:-/root/noturno}; mkdir -p "$O"
cp "$R/decisao.txt" "$O/decisao_$DATA.txt"
{ echo "Candidata aurora-4b-r3 (trocar_r3.sh), noite $DATA"; echo "Regressão: ver $R/atual.json e $R/r3.json"; } > "$O/relatorio_$DATA.txt"
ollama cp aurora-4b-r3 "aurora-4b-n$DATA"
decisao_final "$DATA" "$O"; DECIDIDO=1
echo "DECISÃO: a aurora-4b anterior fica em produção; estado em $O/decisao_$DATA.txt"
ollama list | grep "^aurora-4b:"; ollama ps
echo ESTADO=PRONTO
