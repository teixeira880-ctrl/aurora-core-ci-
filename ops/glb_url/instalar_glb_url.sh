#!/bin/bash
U=/opt/aurora/core/aurora_unified; PY=/opt/aurora/venv/bin/python; T=$(date +%Y%m%d%H%M)
echo "== $(date) glb por URL"
cp $U/app.py $U/app.py.antes_glb_$T; cp $U/extras.py $U/extras.py.antes_glb_$T
volta(){ cp $U/app.py.antes_glb_$T $U/app.py; cp $U/extras.py.antes_glb_$T $U/extras.py; systemctl restart aurora-gateway; echo "REVERTIDO: $*"; exit 1; }
$PY /root/aplicar_glb_url.py || volta "patch"
cd /opt/aurora/core && $PY -m py_compile aurora_unified/app.py aurora_unified/extras.py || volta "compilação"
systemctl restart aurora-gateway; sleep 6
vivo(){ c=$(curl -s -o /dev/null -w '%{http_code}' -m 3 localhost:8790/health); [ "$c" = 200 ] || [ "$c" = 401 ]; }
for i in 1 2 3 4 5 6 7 8; do vivo && break; sleep 3; done; vivo || volta "gateway não arrancou"
# teste da rota: um GLB pequeno de teste, servido sem chave
mkdir -p /var/lib/aurora/data/modelos3d; I=00000000000000000000000000000abc; printf 'glTFteste' > /var/lib/aurora/data/modelos3d/$I.glb
c=$(curl -s -o /tmp/g.bin -w '%{http_code}' -m 5 localhost:8790/v1/aurora/modelos3d/$I/content); rm -f /var/lib/aurora/data/modelos3d/$I.glb
[ "$c" = 200 ] && grep -q glTFteste /tmp/g.bin || volta "rota modelos3d ($c)"; echo "rota modelos3d: ok"
c=$(curl -s -o /dev/null -w '%{http_code}' -m 5 localhost:8790/v1/aurora/modelos3d/../app.py/content); echo "rota com id inválido: $c"
c=$(curl -s -o /dev/null -w '%{http_code}' -m 5 localhost:8790/v1/aurora/run); echo "/v1/aurora/run sem chave: $c (deve ser 401)"
echo "== regressão"; bash /root/reg_check4.sh > /root/reg_glb.txt 2>&1; R=$(grep -oE "[0-9]+/[0-9]+" /root/reg_glb.txt | tail -1); echo "regressão: $R"
grep -iE "FALH|FAIL|✗|NOK" /root/reg_glb.txt | head -3 | cut -c1-250
[ "$R" = "24/24" ] || volta "regressão $R"
echo "== $(date) FIM_GLB"
