#!/usr/bin/env bash
# Instala o porteiro da Aurora (máquina pequena, sempre ligada). Corre como root; espera os ficheiros em /root/porteiro/
set -uo pipefail
exec > >(tee /root/instalar_porteiro.log) 2>&1
S=/root/porteiro; HOST=$(curl -s http://169.254.42.42/conf | sed -n 's/^ID=//p').pub.instances.scw.cloud
# endereço só para transferências: na app Android abre no navegador do telemóvel (não está no allowNavigation)
DLH=$(curl -s http://169.254.42.42/conf | sed -n 's/^PUBLIC_IP_ADDRESS=//p' | tr . -).sslip.io
echo "== $(date -u +%FT%TZ) porteiro em $HOST"
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq && apt-get install -y -qq python3-venv curl >/dev/null
mkdir -p /opt/porteiro/app /etc/porteiro /var/lib/porteiro; chmod 700 /etc/porteiro /var/lib/porteiro
[ -x /opt/porteiro/venv/bin/python ] || python3 -m venv /opt/porteiro/venv
/opt/porteiro/venv/bin/pip install -q --upgrade pip; /opt/porteiro/venv/bin/pip install -q fastapi uvicorn httpx
cp $S/porteiro.py /opt/porteiro/
rm -rf /opt/porteiro/app && cp -r $S/app /opt/porteiro/app
if [ ! -f /etc/porteiro/config.json ]; then
  umask 077; cat > /etc/porteiro/config.json <<CONF
{"scw_zone": "fr-par-2", "scw_server": "71af0a90-ab7d-463e-af9c-e7da1811fa28", "scw_host": "71af0a90-ab7d-463e-af9c-e7da1811fa28.pub.instances.scw.cloud",
 "rp_volume": "cmxfzqfk9000007jvat094vf3", "rp_image": "runpod/pytorch:3.0.0-cu1320-torch280-ubuntu2404",
 "rp_gpus": ["NVIDIA L40S", "NVIDIA RTX 6000 Ada Generation", "NVIDIA A40", "NVIDIA L40", "NVIDIA RTX A6000"], "rp_preco_max": 3.0,
 "ssh_pub": "$(cat $S/aurora_gpu.pub | tr -d '\r\n')", "inativo_min": 30}
CONF
fi
/opt/porteiro/venv/bin/python -c "import json,sys; p='/etc/porteiro/config.json'; c=json.load(open(p)); c['dl_host']=sys.argv[1]; json.dump(c,open(p,'w'),indent=1)" "$DLH"
/opt/porteiro/venv/bin/python -B $S/juntar_chaves_porteiro.py $S/keys.json $(ls $S/*.txt 2>/dev/null)
cat > /etc/systemd/system/porteiro.service <<UNIT
[Unit]
Description=Porteiro da Aurora
After=network-online.target
[Service]
WorkingDirectory=/opt/porteiro
ExecStart=/opt/porteiro/venv/bin/python -B -m uvicorn porteiro:app --host 127.0.0.1 --port 9000
Restart=always
[Install]
WantedBy=multi-user.target
UNIT
[ -x /usr/local/bin/caddy ] || { curl -fsSL "https://caddyserver.com/api/download?os=linux&arch=amd64" -o /usr/local/bin/caddy && chmod +x /usr/local/bin/caddy; }
mkdir -p /etc/caddy; cat > /etc/caddy/Caddyfile <<CADDY
$HOST {
	handle_path /app/* {
		header Cache-Control "no-cache"
		root * /opt/porteiro/app
		file_server
	}
	handle {
		reverse_proxy 127.0.0.1:9000 {
			transport http {
				response_header_timeout 900s
			}
		}
	}
}
$DLH {
	handle /dl/* {
		reverse_proxy 127.0.0.1:9000
	}
	respond 404
}
CADDY
cat > /etc/systemd/system/caddy.service <<UNIT
[Unit]
Description=Caddy (HTTPS do porteiro)
After=network-online.target
[Service]
ExecStart=/usr/local/bin/caddy run --config /etc/caddy/Caddyfile --adapter caddyfile
Environment=XDG_DATA_HOME=/var/lib/caddy XDG_CONFIG_HOME=/var/lib/caddy
Restart=always
AmbientCapabilities=CAP_NET_BIND_SERVICE
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload; systemctl enable -q --now porteiro caddy; systemctl restart porteiro caddy
for i in $(seq 1 40); do c=$(curl -s -o /dev/null -w '%{http_code}' https://$HOST/app/version.json); [ "$c" = 200 ] && break; sleep 3; done
echo "https://$HOST/app/version.json -> $c $(curl -s https://$HOST/app/version.json)"
echo "https://$HOST/v1/models (sem chave) -> $(curl -s -o /dev/null -w '%{http_code}' https://$HOST/v1/models)"
echo "porteiro: $(systemctl is-active porteiro) caddy: $(systemctl is-active caddy)"
echo "ENDERECO=https://$HOST/v1"
echo "== PRONTO"
