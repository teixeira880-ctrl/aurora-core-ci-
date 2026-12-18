#!/usr/bin/env bash
# Instala a Aurora completa (Core + Gateway + worker) na máquina GPU da Scaleway, a usar o Ollama local (instalar_gpu.sh).
# Exposição: só HTTPS (Caddy, certificado Let's Encrypt no nome público da instância) e só /health, /v1/models e /v1/aurora/run.
# Dashboard, admin, ficheiros e memória NÃO são expostos. Os serviços internos ficam em 127.0.0.1.
# Uso (como root): bash aurora_nuvem.sh   — espera /root/aurora-core.tgz e /root/aurora-dados.tgz
set -euo pipefail
exec > >(tee -a /root/aurora_nuvem.log) 2>&1
echo "== $(date -u +%FT%TZ) instalar Aurora na nuvem"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq python3-venv caddy curl >/dev/null
echo "== código e dados"
install -d -m 755 /opt/aurora /var/log/aurora
install -d -m 700 /var/lib/aurora /etc/aurora /etc/aurora/secrets
rm -rf /opt/aurora/core.new; mkdir /opt/aurora/core.new; tar xzf /root/aurora-core.tgz -C /opt/aurora/core.new
rm -rf /opt/aurora/core.old; [ -d /opt/aurora/core ] && mv /opt/aurora/core /opt/aurora/core.old; mv /opt/aurora/core.new /opt/aurora/core
if [ ! -d /var/lib/aurora/data ]; then
  mkdir /var/lib/aurora/data; tar xzf /root/aurora-dados.tgz -C /var/lib/aurora/data
  # a memória validada (82 notas, da chave dos exames) também fica disponível para a chave do telemóvel
  if [ -d /var/lib/aurora/data/memory/289a2ad597a9 ] && [ -d /var/lib/aurora/data/memory/8e8e176f0b36 ]; then
    cp /var/lib/aurora/data/memory/289a2ad597a9/* /var/lib/aurora/data/memory/8e8e176f0b36/
  fi
fi
echo "notas na memória do telemóvel: $(ls /var/lib/aurora/data/memory/8e8e176f0b36 2>/dev/null | wc -l)"
echo "== Python"
[ -x /opt/aurora/venv/bin/python ] || python3 -m venv /opt/aurora/venv
/opt/aurora/venv/bin/pip install -q --upgrade pip
/opt/aurora/venv/bin/pip install -q -r /opt/aurora/core/requirements.txt
echo "== configuração (chaves internas novas, só nesta máquina)"
if [ ! -f /etc/aurora/aurora.env ]; then
  CK=$(python3 -c 'import secrets;print(secrets.token_urlsafe(32))'); WT=$(python3 -c 'import secrets;print(secrets.token_urlsafe(32))')
  umask 077; cat > /etc/aurora/aurora.env <<CONF
AUA_ROOT=/opt/aurora/core
AUA_DATA=/var/lib/aurora/data
AUA_LOGS=/var/log/aurora
AUA_SECRET_DIR=/etc/aurora/secrets
AUA_SECRET_BACKEND=testfile
AURORA_API_KEY=$CK
AUA_CORE_KEY=$CK
AUA_WORKER_TOKEN=$WT
AUA_CORE_URL=http://127.0.0.1:8781
AUA_WORKER_URL=http://127.0.0.1:8782
AUA_GATEWAY_PORT=8790
AUA_WORKER_PORT=8782
CORE_PRO_MODEL=qwen3:30b-a3b-instruct-2507-q4_K_M
CONF
fi
mk(){ cat > /etc/systemd/system/aurora-$1.service <<UNIT
[Unit]
Description=Aurora $1
After=network-online.target ollama.service
Wants=network-online.target
[Service]
WorkingDirectory=/opt/aurora/core
EnvironmentFile=/etc/aurora/aurora.env
ExecStart=/opt/aurora/venv/bin/python -B $2
Restart=always
RestartSec=3
StandardOutput=append:/var/log/aurora/$1.out
StandardError=append:/var/log/aurora/$1.out
[Install]
WantedBy=multi-user.target
UNIT
}
mk core "-m uvicorn server.main:app --host 127.0.0.1 --port 8781"
mk worker "aurora_unified/worker.py"
mk gateway "aurora_unified/run_gateway.py"
systemctl daemon-reload
systemctl enable -q aurora-core aurora-worker aurora-gateway
systemctl restart aurora-core aurora-worker aurora-gateway
for i in $(seq 1 60); do curl -sf http://127.0.0.1:8790/health >/dev/null && curl -sf http://127.0.0.1:8781/live >/dev/null && break; sleep 1; done
echo "gateway: $(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8790/health) core: $(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8781/live)"
echo "== HTTPS"
ID=$(curl -s http://169.254.42.42/conf | sed -n 's/^ID=//p')
HOST="$ID.pub.instances.scw.cloud"
echo "$HOST" > /etc/aurora/host
if grep -q mygaelon /etc/caddy/Caddyfile 2>/dev/null; then echo "Caddyfile da plataforma MyGaelon mantido"; else
cat > /etc/caddy/Caddyfile <<CADDY
$HOST {
	@api path /health /v1/models /v1/aurora/run
	handle @api {
		reverse_proxy 127.0.0.1:8790 {
			transport http {
				response_header_timeout 300s
			}
		}
	}
	handle {
		respond 404
	}
}
CADDY
fi
systemctl enable -q caddy; systemctl reload caddy || systemctl restart caddy
echo "== desligar sozinha (30 min sem perguntas)"
install -m 755 /root/autooff.py /opt/aurora/autooff.py
cat > /etc/systemd/system/aurora-autooff.service <<UNIT
[Unit]
Description=Aurora: desliga a máquina (Scaleway poweroff) após inatividade
[Service]
Type=oneshot
ExecStart=/usr/bin/python3 /opt/aurora/autooff.py
UNIT
cat > /etc/systemd/system/aurora-autooff.timer <<UNIT
[Unit]
Description=Aurora: verificar inatividade a cada 5 min
[Timer]
OnBootSec=5min
OnUnitActiveSec=5min
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload; systemctl enable -q --now aurora-autooff.timer
[ -s /etc/aurora/scw.key ] && echo "chave Scaleway: presente" || echo "chave Scaleway: EM FALTA (o desligar automático fica inativo até correr NUVEM_CHAVE_SCW.cmd)"
echo "== verificação HTTPS"
for i in $(seq 1 30); do c=$(curl -s -o /dev/null -w '%{http_code}' https://$HOST/health || true); [ "$c" = 200 ] && break; sleep 3; done
echo "https://$HOST/health -> $c"
echo "https://$HOST/admin -> $(curl -s -o /dev/null -w '%{http_code}' https://$HOST/admin)"
echo "ENDERECO_APP=https://$HOST/v1"
echo "== PRONTO"
