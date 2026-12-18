
## 14. Fase 2 — Centro de Controlo / supervisor permanente (2026-12-02, consolidado, NÃO ativado)
- Entregue sem reiniciar nada: `supervisor/` (service, manager, tunnel, secrets_store, procs, backups, tray, launcher, cli), `ops/INSTALL_AURORA.ps1`, `dashboard/aurora.ico`, dashboard com novas vistas, `aurora_unified/app.py` (modo manutenção 503), `worker.py` (GET /health), `server/admin_api.py` (portas por ambiente, proxy resiliente).
- Backup dos originais: `backups/control-20261202-pre/`.
- Documentação, procedimento de ativação e matriz de testes Linux vs Windows: `aurora_unified/docs/CONTROL_CENTER.md`.
- Os processos atuais continuam com o código antigo em memória até serem reiniciados pelo supervisor (ver §6 do documento).
- Credenciais dos clientes (incl. ConstruPilot) e túnel atual: intocados.

## 15. Release candidate (2026-12-02)
- Entregues: supervisor/{manager,service,cli,backups,validate}.py, aurora_unified/keystore.py (tombstones), tests/revocation_test.py, ops/INSTALL_AURORA.ps1, ops/integrity_manifest.sha256.
- Chave construpilot [id omitido] REVOGADA (data\revoked.json). Nenhuma chave nova. Nenhum serviço/túnel parado (sem acesso Windows).
- Pendente: executar INSTALL_AURORA.ps1 e supervisor.validate no Windows.
