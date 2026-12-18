#!/bin/bash
# Cópia de segurança diária da produção da Aurora (código e configuração, SEM segredos, SEM dados de clientes, SEM modelos).
# 1) junta os ficheiros num repositório git local (/var/backups/aurora-producao) — um commit por dia (histórico completo);
# 2) se existir a chave de deploy /root/.ssh/aurora_backup_github (escrita no GitHub), envia para o ramo producao/diario.
set -u
R=/var/backups/aurora-producao; W=$R/arvore; mkdir -p $W; cd $W
[ -d .git ] || { git init -q -b producao/diario; git config user.name "Aurora backup"; git config user.email "backup@aurora.local"; }
rm -rf $W/opt $W/etc $W/root
copia(){ for src in "$@"; do [ -e "$src" ] || continue; mkdir -p "$W$(dirname "$src")"; rsync -a \
  --exclude '*.env' --exclude 'venv*' --exclude '__pycache__' --exclude 'hf' --exclude 'modelos' --exclude 'models' --exclude '*.gguf' \
  --exclude '*.safetensors' --exclude '*.bin' --exclude '*.pt' --exclude '*.pth' --exclude '*.ckpt' --exclude 'data' --exclude 'node_modules' \
  --exclude '*.antes_*' --exclude '*.bak*' --exclude '*.log' --exclude '*.jsonl' --exclude '*.db' --exclude '*.sqlite*' --exclude 'ADMIN_SETUP_CODE*' \
  --exclude 'keys.json*' --exclude 'revoked.json' --exclude '*.pem' --exclude '*.key' --exclude 'id_*' --exclude '.git' --max-size=5m \
  "$src" "$W$(dirname "$src")/"; done; }
copia /opt/aurora/core /opt/aurora-img/servico_imagem.py /opt/aurora-video/servico_video.py /opt/aurora-visao/servico_visao.py \
      /opt/aurora-vozid/vozid.py /root/noturno_src /root/reg_check4.sh /opt/porteiro/Caddyfile
mkdir -p $W/etc/systemd/system && cp /etc/systemd/system/aurora-*.service /etc/systemd/system/aurora-*.timer $W/etc/systemd/system/ 2>/dev/null
# só os NOMES das variáveis de ambiente (os valores ficam no servidor)
mkdir -p $W/etc/aurora && sed -E 's/^([A-Za-z_][A-Za-z0-9_]*)=.*/\1=<no servidor>/' /etc/aurora/aurora.env > $W/etc/aurora/aurora.env.nomes 2>/dev/null
# varrimento de segredos: qualquer ficheiro suspeito sai da cópia
PAD='(sk-[A-Za-z0-9]{20,}|rpa_[A-Za-z0-9]{20,}|chavedatuaaurora_[A-Za-z0-9_-]{8,}|BEGIN [A-Z ]*PRIVATE KEY|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|hf_[A-Za-z0-9]{30,}|xox[bp]-[A-Za-z0-9-]{20,})'
SUS=$(grep -rlE "$PAD" $W --exclude-dir=.git 2>/dev/null)
for f in $SUS; do echo "segredo encontrado, retirado: ${f#$W}"; rm -f "$f"; done
cat > $W/LEIA-ME.md <<M
# Produção da Aurora — cópia diária
Código e configuração da GPU (Scaleway) em $(date -u +%F). Sem segredos (chaves, .env), sem dados de clientes, sem modelos.
Ficheiros retirados pelo varrimento de segredos hoje: $(echo "$SUS" | grep -c . )
Restaurar: copiar as pastas para os mesmos caminhos, recriar os venvs e o /etc/aurora/aurora.env a partir do cofre.
M
git add -A; git diff --cached --quiet && echo "sem alterações hoje" || git commit -qm "producao $(date -u +%F)" && echo "commit $(git rev-parse --short HEAD), $(git ls-files | wc -l) ficheiros"
du -sh $W/.git | cut -f1 | sed 's/^/tamanho do histórico: /'
if [ -f /root/.ssh/aurora_backup_github ]; then
  GIT_SSH_COMMAND="ssh -i /root/.ssh/aurora_backup_github -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new" \
    git push -q git@github.com:angelocunha95-cell/aurora-core.git producao/diario:producao/diario && echo "enviado para o GitHub (producao/diario)" || echo "AVISO: envio para o GitHub falhou (a chave de deploy tem escrita?)"
else echo "GitHub: falta a chave de deploy (cópia local feita)"; fi
