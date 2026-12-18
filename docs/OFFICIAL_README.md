# Aurora oficial — como usar

Tudo em PowerShell, em `C:\AuroraAPI`. Nada é exposto à Internet; o Cloudflare Tunnel nunca é iniciado.

```powershell
cd C:\AuroraAPI
.\AURORA.ps1 status                 # só leitura: versão, commit, processos, DESATUALIZADO?
.\AURORA.ps1 start                  # inicia o que falta (núcleo 8000 + Unified 8001); pede a chave do núcleo (não é gravada)
.\AURORA.ps1 test                   # identidade da versão + testes reais da Unified
.\AURORA.ps1 stop -Yes              # para só processos Aurora (-AdoptCore para os iniciados fora do script)
.\AURORA.ps1 restart -Yes           # stop → portas livres → start → status   (1.ª vez: -AdoptCore, o núcleo atual foi iniciado fora do script)
.\AURORA.ps1 update -Yes            # backup verificado → restart → status → test   (-BackupOnly | -SkipTest | -Pull)
.\AURORA.ps1 rollback -Yes          # repõe o último backup verificado (-Backup <pasta> | -IncludeData)
```

`stop`, `restart`, `update` e `rollback` exigem `-Yes` de propósito: só depois de coordenar com as outras sessões (`docs\COORDINATION.md`).

## Garantias
- **Sem processos antigos:** `restart`/`update` só arrancam depois de confirmar que 8000/8001/8002 ficaram livres; `status` marca `DESATUALIZADO` qualquer processo que arrancou antes da última alteração do código em disco.
- **Backups verificáveis:** `backups\official\<data>-<motivo>\` com `SHA256.txt`, `meta.json` e cópia separada das chaves/estado (`data\`). Um backup em que um ficheiro mudou durante a cópia é declarado INCONSISTENTE e a operação aborta.
- **Chaves e dados preservados:** o rollback não repõe `data\` (chaves, ledger, estado) a menos que peça `-IncludeData`. Nada é apagado.
- **Ollama não é tocado.** O gateway é gerido pelo `control.py` da Unified (um único gateway).

## Git (uma vez, janela coordenada)
```powershell
.\ops\INIT_GIT_OFFICIAL.ps1                                 # mostra o plano e verifica (não altera nada)
.\ops\INIT_GIT_OFFICIAL.ps1 -Execute -ConfirmStaged -OtherSessionsPaused   # só com as outras sessões paradas e o resumo revisto
.\ops\AUDIT_GIT_SECRETS.ps1 -Mode History                   # auditoria do histórico (HIGH bloqueia; valores nunca são gravados)
```
Não há remoto e o hook `pre-push` bloqueia qualquer push até o utilizador autorizar.

## Estado
**Nenhum `.ps1` foi executado em PowerShell** (foram escritos sem acesso ao Windows). Primeiro, verificação de sintaxe sem executar:
```powershell
foreach ($f in 'AURORA.ps1','ops\INIT_GIT_OFFICIAL.ps1','ops\AUDIT_GIT_SECRETS.ps1') { $e=$null; [void][System.Management.Automation.Language.Parser]::ParseFile((Resolve-Path $f),[ref]$null,[ref]$e); "$f : $(if($e){$e}else{'sintaxe OK'})" }
```
Depois, por esta ordem: `status` → `update -Yes -BackupOnly` → plano do Git. Reinício, Git e workers só na janela coordenada.
