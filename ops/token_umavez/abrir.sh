#!/bin/bash
# No porteiro: arranca a página de uso único e acrescenta a rota /umavez/<código>/ ao Caddy (com backup e validação).
set -u
C=/etc/caddy/Caddyfile; COD=${1:?código aleatório}   # ex.: python3 -c 'import secrets;print(secrets.token_hex(16))'
cp $C /etc/caddy/Caddyfile.bak_umavez
rm -f /root/hf_token_umavez
echo $COD > /root/umavez_cod; chmod 600 /root/umavez_cod
pkill -f /root/umavez.py; nohup python3 /root/umavez.py > /root/umavez.log 2>&1 &
python3 - <<'P'
p="/etc/caddy/Caddyfile"; s=open(p).read(); cod=open("/root/umavez_cod").read().strip()
alvo="\thandle {\n\t\treverse_proxy 127.0.0.1:9000"
assert s.count(alvo)==1, "padrao"
s=s.replace(alvo, "\thandle_path /umavez/%s/* {\n\t\treverse_proxy 127.0.0.1:9100\n\t}\n%s" % (cod, alvo), 1)
open(p,"w").write(s)
P
if caddy validate --config $C --adapter caddyfile >/dev/null 2>&1; then caddy reload --config $C --adapter caddyfile >/dev/null 2>&1 && echo ROTA_ABERTA; else echo FALHA_VALIDAR; cp /etc/caddy/Caddyfile.bak_umavez $C; fi
sleep 2; curl -s -o /dev/null -w "pagina %{http_code}\n" https://854547a3-aab2-4160-b47c-c04e99c23032.pub.instances.scw.cloud/umavez/$COD/
