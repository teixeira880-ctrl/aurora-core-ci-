#!/bin/bash
set -u
install -m 700 /root/backup_producao.sh /usr/local/bin/aurora-backup-producao
cat > /etc/systemd/system/aurora-backup.service <<'U'
[Unit]
Description=Aurora: cópia de segurança diária da produção (sem segredos)
[Service]
Type=oneshot
Nice=15
IOSchedulingClass=idle
ExecStart=/usr/local/bin/aurora-backup-producao
U
cat > /etc/systemd/system/aurora-backup.timer <<'U'
[Unit]
Description=Aurora: cópia de segurança diária às 05:17 (Paris)
[Timer]
OnCalendar=*-*-* 05:17:00 Europe/Paris
Persistent=true
[Install]
WantedBy=timers.target
U
systemctl daemon-reload && systemctl enable --now aurora-backup.timer
# chave de deploy só para o backup (a parte privada nunca sai do servidor)
[ -f /root/.ssh/aurora_backup_github ] || ssh-keygen -q -t ed25519 -N "" -C "aurora-backup-gpu" -f /root/.ssh/aurora_backup_github
echo "== primeira cópia:"; /usr/local/bin/aurora-backup-producao 2>&1 | tail -12
echo "== ficheiros na cópia:"; cd /var/backups/aurora-producao/arvore && git ls-files | cut -d/ -f1-3 | sort | uniq -c | sort -rn | head -12
echo "== próximo: $(systemctl list-timers aurora-backup.timer --no-pager | sed -n 2p | cut -c1-40)"
echo "== CHAVE PÚBLICA (pode ser partilhada):"; cat /root/.ssh/aurora_backup_github.pub
R=$(bash /root/reg_check4.sh 2>&1); echo "$R" | grep -E "[0-9]+ */ *24" | tail -1
