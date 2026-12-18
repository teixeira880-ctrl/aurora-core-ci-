#!/usr/bin/env bash
# Para o pod RunPod (deixa de pagar a GPU) após 30 min sem pedidos à Aurora (o modelo fica sempre carregado enquanto o pod está ligado).
W=/workspace/aurora
eval "$(tr '\0' '\n' < /proc/1/environ | grep -E '^RUNPOD_(POD_ID|API_KEY)=' | sed 's/^/export /')"
while true; do
  sleep 300
  [ "$(cut -d. -f1 /proc/uptime)" -lt 1800 ] && continue
  last=$(stat -c %Y $W/data/usage/*.jsonl $W/logs/gateway.out 2>/dev/null | sort -n | tail -1)
  [ -n "$last" ] && [ $(( $(date +%s) - last )) -lt 1800 ] && continue
  echo "$(date -u +%FT%TZ) inativo 30 min: a parar o pod $RUNPOD_POD_ID" >> $W/logs/autooff.log
  if command -v runpodctl >/dev/null; then runpodctl stop pod "$RUNPOD_POD_ID" >> $W/logs/autooff.log 2>&1 && continue; fi
  curl -s https://api.runpod.io/graphql -H "Authorization: Bearer $RUNPOD_API_KEY" -H "Content-Type: application/json" \
    -d "{\"query\":\"mutation{podStop(input:{podId:\\\"$RUNPOD_POD_ID\\\"}){id desiredStatus}}\"}" >> $W/logs/autooff.log 2>&1
done
