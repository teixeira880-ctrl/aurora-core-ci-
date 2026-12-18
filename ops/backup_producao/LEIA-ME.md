# Cópia de segurança diária da produção (instalada 12/12/2026)
- Timer aurora-backup.timer: todos os dias às 05:17 (Paris), prioridade baixa.
- Repositório local: /var/backups/aurora-producao/arvore (ramo producao/diario, um commit por dia). 1.ª cópia: 447 ficheiros, 4,5 MB.
- Sem segredos: exclui .env, keys.json, chaves, dados, modelos, venvs; varrimento de padrões de chaves retira ficheiros suspeitos
  (1.º dia: tests/supervisor_test.py retirado). aurora.env só com os NOMES das variáveis.
- GitHub: falta adicionar a chave de deploy (com escrita) no repositório angelocunha95-cell/aurora-core — precisa de admin (Ângelo):
  Settings → Deploy keys → Add deploy key → título «aurora-backup-gpu», marcar «Allow write access», colar:
  ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIG59O3NUSjPkpPsM3suo8w17szMhUvNpBx3KJmSS385U aurora-backup-gpu
  A partir daí o envio para o ramo producao/diario é automático (o mesmo script).
