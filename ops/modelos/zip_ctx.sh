#!/bin/bash
# ZIP completo: o texto dos ficheiros chega ao modelo até 160 000 carateres (antes 12 000). Volta atrás se falhar.
E=/etc/aurora/aurora.env; T=$(date +%Y%m%d%H%M); cp $E $E.antes_zip_$T; chmod 600 $E.antes_zip_$T
grep -q '^AUA_FILE_MAX_TEXT=' $E && sed -i 's/^AUA_FILE_MAX_TEXT=.*/AUA_FILE_MAX_TEXT=160000/' $E || echo 'AUA_FILE_MAX_TEXT=160000' >> $E
grep -c '^AUA_FILE_MAX_TEXT=160000' $E
volta(){ cp $E.antes_zip_$T $E; systemctl restart aurora-gateway; echo "REVERTIDO: $*"; exit 1; }
systemctl restart aurora-gateway; sleep 6
vivo(){ c=$(curl -s -o /dev/null -w '%{http_code}' -m 3 localhost:8790/health); [ "$c" = 200 ] || [ "$c" = 401 ]; }
for i in 1 2 3 4 5 6 7 8; do vivo && break; sleep 3; done; vivo || volta "gateway não arrancou"
P=$(systemctl show -p MainPID --value aurora-gateway); tr '\0' '\n' < /proc/$P/environ | grep -c '^AUA_FILE_MAX_TEXT=160000'
echo "== regressão"; bash /root/reg_check4.sh > /root/reg_zip.txt 2>&1; R=$(grep -oE "[0-9]+/[0-9]+" /root/reg_zip.txt | tail -1); echo "regressão: $R"
[ "$R" = "24/24" ] || volta "regressão $R"
echo FIM_ZIP
