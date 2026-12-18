#!/bin/bash
# No porteiro: recebe a chave já copiada para /root/entrega_chave, grava os dois códigos ($1 Martinho, $2 Ângelo), arranca a página e abre a rota no Caddy.
set -u
C=/etc/caddy/Caddyfile; [ -s /root/entrega_chave ] || { echo FALTA_CHAVE; exit 1; }
chmod 600 /root/entrega_chave; umask 077
printf '%s Martinho_Araujo\n%s Angelo_Cunha\n' "${1:?}" "${2:?}" > /root/entrega_codigos
grep -q "/entrega/\*" $C || cp $C /etc/caddy/Caddyfile.bak_entrega
pkill -f /root/entrega.py; nohup python3 /root/entrega.py > /dev/null 2>&1 &
python3 - <<'P'
p="/etc/caddy/Caddyfile"; s=open(p).read()
alvo="\thandle {\n\t\treverse_proxy 127.0.0.1:9000"
assert s.count(alvo)==1, "padrao"
if "/entrega/*" not in s:
    s=s.replace(alvo, "\thandle_path /entrega/* {\n\t\treverse_proxy 127.0.0.1:9101\n\t}\n%s" % alvo, 1)
open(p,"w").write(s)
P
if caddy validate --config $C --adapter caddyfile >/dev/null 2>&1; then caddy reload --config $C --adapter caddyfile >/dev/null 2>&1 && echo ROTA_ABERTA; else echo FALHA_VALIDAR; cp /etc/caddy/Caddyfile.bak_entrega $C; fi
sleep 2; curl -s -o /dev/null -w "teste codigo falso %{http_code}\n" https://854547a3-aab2-4160-b47c-c04e99c23032.pub.instances.scw.cloud/entrega/00000000/
echo "chave no porteiro: $(stat -c %a /root/entrega_chave) $(wc -c < /root/entrega_chave) bytes"
