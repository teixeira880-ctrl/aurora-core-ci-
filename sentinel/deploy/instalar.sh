#!/bin/bash
# Instalação/atualização da Sentinela no construpilot-prod-01. Idempotente: pode correr-se as vezes que for preciso.
#   curl/scp este ficheiro para o servidor e:  bash instalar.sh
# Não imprime nenhum segredo. Não reinicia nem altera os contentores do ConstruPilot.
set -euo pipefail
B=/opt/sentinela; E=/etc/sentinela; V=/var/lib/sentinela; RAMO=${RAMO:-claude/sentinela}
mkdir -p $B $E $V; chmod 700 $E

echo "== 1. código ($RAMO)"
if [ "${SEM_GIT:-}" = 1 ]; then echo "   código já copiado para $B/aurora-core/sentinel"
elif [ -d $B/aurora-core/.git ]; then
  git -C $B/aurora-core fetch -q --depth 1 origin $RAMO && git -C $B/aurora-core checkout -q -B $RAMO FETCH_HEAD
else
  git clone -q --depth 1 -b $RAMO https://github.com/angelocunha95-cell/aurora-core $B/aurora-core
fi
[ "${SEM_GIT:-}" = 1 ] || git -C $B/aurora-core log -1 --format='   %h %s'
cp $B/aurora-core/sentinel/deploy/docker-compose.sentinela.yml $B/

echo "== 2. configuração ($E/sentinela.env)"
F=$E/sentinela.env
[ -f $F ] || sed -E 's/[[:space:]]+#.*$//; s/[[:space:]]+$//' $B/aurora-core/sentinel/deploy/sentinela.env.example > $F
chmod 600 $F
put(){ # put CHAVE valor — só preenche se estiver vazio
  grep -q "^$1=." $F && return 0
  if grep -q "^$1=" $F; then sed -i "s|^$1=.*|$1=$2|" $F; else echo "$1=$2" >> $F; fi; }
put SENTINEL_BUS_SECRET "$(openssl rand -hex 32)"
put SENTINEL_APPROVE_TOKEN "$(openssl rand -hex 24)"
# ligação à Aurora que o ConstruPilot já usa (mesmo consumidor, nenhuma chave nova)
CPENV=$(docker exec construpilot-backend-pt-1 env 2>/dev/null || true)
val(){ echo "$CPENV" | grep -E "^($1)=" | head -1 | cut -d= -f2- || true; }
AB=$(val 'AURORA_BASE_URL|AURORA_API_BASE|AURORA_URL'); AK=$(val 'AURORA_API_KEY|AURORA_KEY'); AM=$(val 'AURORA_MODEL')
# a configuração real está em Admin → IA (base partilhada pt/fr): lida dentro do contentor, nada é impresso
if [ -z "$AK" ]; then
  CFGA=$(docker exec construpilot-backend-pt-1 sh -c 'cd /app/backend && python -c "
import asyncio
from engines import aurora
c = asyncio.run(aurora.config(True))
print(c.get(\"url\") or \"\"); print(c.get(\"chave\") or \"\"); print(c.get(\"modelo\") or \"\")
"' 2>/dev/null | tail -3 || true)
  AB=$(echo "$CFGA" | sed -n 1p); AK=$(echo "$CFGA" | sed -n 2p); AM=$(echo "$CFGA" | sed -n 3p)
fi
AB=${AB%/v1}; AB=${AB%/}
[ -n "$AB" ] && { put SENTINEL_LLM_BASE "$AB"; put AURORA_PUBLIC_URL "$AB"; }
[ -n "$AK" ] && { put SENTINEL_LLM_KEY "$AK"; put AURORA_API_KEY "$AK"; }
[ -n "$AM" ] && put SENTINEL_LLM_MODEL "$AM"
# GitHub: token já existente no servidor (gh), se houver
if ! grep -q '^GITHUB_TOKEN=.' $F && command -v gh >/dev/null && T=$(gh auth token 2>/dev/null); then put GITHUB_TOKEN "$T"; fi
[ -f $E/aurora_ssh ] || { touch $E/aurora_ssh; chmod 600 $E/aurora_ssh; }
for k in SENTINEL_LLM_BASE AURORA_API_KEY GITHUB_TOKEN AURORA_SSH RESEND_API_KEY; do
  grep -q "^$k=." $F && echo "   $k: ok" || echo "   $k: em falta (essa parte fica desligada)"; done

echo "== 3. arranque"
cd $B && docker compose -f docker-compose.sentinela.yml up -d --build 2>&1 | tail -3
for i in $(seq 1 30); do
  a=$(curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8890/health || true); b=$(curl -s -o /dev/null -w "%{http_code}" http://127.0.0.1:8891/health || true)
  [ "$a" = 200 ] && [ "$b" = 200 ] && break; sleep 3; done
echo "   sentinela-construpilot: $a · sentinela-aurora: $b"
sleep 40
T=$(grep '^SENTINEL_APPROVE_TOKEN=' $F | cut -d= -f2)
curl -s -H "Authorization: Bearer $T" http://127.0.0.1:8890/estado | python3 -c 'import json,sys; d=json.load(sys.stdin); print("   par visto há", d["par_visto_s"], "s · cérebro:", d["cerebro"], "· abertos:", len(d["abertos"]))' || true
echo SENTINELA_FIM
