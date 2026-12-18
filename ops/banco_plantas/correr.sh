#!/bin/bash
set -a; . /etc/aurora/aurora.env; set +a
cd /opt/aurora/core/aurora_unified && /opt/aurora/venv/bin/python /root/banco_medir.py "$@"
f=$(ls -t /scratch/banco_plantas/resultados/*.json | head -1)
python3 - "$f" <<'PY'
import json,sys
d=json.load(open(sys.argv[1]))
for c,r in d["casos"].items():
    for rota in ("chat","run"):
        x=r[rota]; print("==",c,rota,x["acertos"],"/",x["total"],x["segundos"],"s"); print("falhas:",x["falhas"][:12]); print("resposta:",x["resposta"][:700].replace("\n"," "))
PY
