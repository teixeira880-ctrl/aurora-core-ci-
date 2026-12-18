#!/bin/bash
# No porteiro: retira a rota temporária do Caddy e pára a página.
cp /etc/caddy/Caddyfile.bak_umavez /etc/caddy/Caddyfile && caddy reload --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null 2>&1 && echo ROTA_FECHADA
pkill -f /root/umavez.py; rm -f /root/umavez_cod; true
