#!/bin/bash
# No porteiro: retira a rota, pára a página e apaga com shred o que restar.
cp /etc/caddy/Caddyfile.bak_entrega /etc/caddy/Caddyfile && caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null 2>&1 && echo ROTA_FECHADA
pkill -f /root/entrega.py; shred -u /root/entrega_chave /root/entrega_codigos 2>/dev/null; ls /root/entrega_chave 2>/dev/null || echo CHAVE_APAGADA_NO_PORTEIRO
