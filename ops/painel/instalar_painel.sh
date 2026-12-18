#!/bin/bash
# Painel do registo de pedidos + alertas (fase 0): gera /var/lib/aurora/painel/{painel.html,painel.json,alertas.json} de 10 em 10 min.
# Só lê o registo; não mexe no gateway nem em nenhum serviço.
set -u
mkdir -p /opt/aurora/painel /var/lib/aurora/painel && cp /root/painel_in/painel.py /opt/aurora/painel/
cat > /etc/systemd/system/aurora-painel.service <<'U'
[Unit]
Description=Aurora painel de pedidos e alertas
[Service]
Type=oneshot
Environment=AURORA_GPU_EUR_HORA=2.73 AURORA_ORCAMENTO_DIA=80
ExecStart=/usr/bin/python3 /opt/aurora/painel/painel.py 14
U
cat > /etc/systemd/system/aurora-painel.timer <<'U'
[Unit]
Description=Aurora painel de 10 em 10 minutos
[Timer]
OnBootSec=2min
OnUnitActiveSec=10min
[Install]
WantedBy=timers.target
U
systemctl daemon-reload && systemctl enable --now aurora-painel.timer && systemctl start aurora-painel.service
sleep 3; journalctl -u aurora-painel.service -n 3 --no-pager | tail -2; ls -la /var/lib/aurora/painel/
