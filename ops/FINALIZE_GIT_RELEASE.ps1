# FINALIZE_GIT_RELEASE.ps1 - conclui o Git oficial e os canais STABLE/DEVELOPMENT, com as credenciais protegidas.
#   .\ops\FINALIZE_GIT_RELEASE.ps1            so verifica (nada e alterado)
#   .\ops\FINALIZE_GIT_RELEASE.ps1 -Execute  executa: INIT_GIT_OFFICIAL.ps1 (backup verificado, auditoria de segredos, hook que bloqueia push, sem remotos) e depois `release init`
# Para se: a identidade git nao estiver configurada (nao a invento), houver achados HIGH de segredos ou algum processo usar o rc575.
[CmdletBinding()]
param([switch]$Execute)
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8; $OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
$Root = Split-Path -Parent $PSScriptRoot; $Py = Join-Path $Root '.venv\Scripts\python.exe'
function Fail($m) { Write-Host ('ERRO: ' + $m) -ForegroundColor Red; exit 1 }
Set-Location $Root
if (-not (Get-Command git.exe -ErrorAction SilentlyContinue)) { Fail 'git nao esta instalado.' }
Write-Host '== Protecao de credenciais (.gitignore) =='
$must = @('aurora_unified/data/keys.json', 'aurora_unified/data/revoked.json', 'aurora_unified/data/ADMIN_SETUP_CODE.txt', 'aurora_unified/data/admin_auth.json', 'aurora_unified/data/supervisor.json', 'aurora_unified/logs/core.out', 'backups/x.tar.gz', '.venv/Scripts/python.exe', 'reports/install.txt', 'x/.env', 'ops/state/official.json')
$leak = @()
$tmp = Join-Path $env:TEMP ('aurora_ci_' + [guid]::NewGuid().ToString('N')); & git.exe init --bare -q $tmp
foreach ($f in $must) { $r = & git.exe --git-dir=$tmp --work-tree=$Root check-ignore -q --no-index $f 2>$null; if ($LASTEXITCODE -ne 0) { $leak += $f } }
Remove-Item -Recurse -Force $tmp -ErrorAction SilentlyContinue
if ($leak.Count) { Fail ('NAO ignorados pelo .gitignore (risco de segredos): ' + ($leak -join ', ')) }
Write-Host ('  ' + $must.Count + ' caminhos sensiveis estao ignorados')
if (Test-Path (Join-Path $Root '.git')) { Write-Host '.git ja existe: so falta `release init` (se ainda nao feito).' } 
$name = (& git.exe config user.name); $mail = (& git.exe config user.email)
if (-not $name -or -not $mail) { Fail 'Configure a identidade: git config --global user.name "O seu nome" ; git config --global user.email "o-seu@email" (nao a invento) e repita.' }
Write-Host ('  identidade git: ' + $name)
if (-not $Execute) { Write-Host ''; Write-Host 'Verificacao concluida. Para executar: .\ops\FINALIZE_GIT_RELEASE.ps1 -Execute'; if (-not (Test-Path (Join-Path $Root '.git'))) { & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'INIT_GIT_OFFICIAL.ps1') }; exit 0 }
if (-not (Test-Path (Join-Path $Root '.git'))) {
  & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'INIT_GIT_OFFICIAL.ps1') -Execute -ConfirmStaged -OtherSessionsPaused
  if ($LASTEXITCODE -eq 2) { Fail 'auditoria do historico com achados HIGH: NAO publicar; ver a saida acima.' }
  if ($LASTEXITCODE -ne 0 -and $LASTEXITCODE -ne 1) { Fail 'INIT_GIT_OFFICIAL falhou; ver a saida acima (o rc575 original continua preservado).' }
}
Write-Host '== Canais STABLE / DEVELOPMENT =='
$env:AUA_DATA = Join-Path $Root 'aurora_unified\data'
& $Py (Join-Path $Root 'aurora_unified\control.py') release init
if ($LASTEXITCODE -ne 0) { Fail '`release init` falhou; ver acima.' }
& $Py (Join-Path $Root 'aurora_unified\control.py') release status
Write-Host '== Verificacoes finais =='
$remotes = @(& git.exe remote); Write-Host ('  remotos configurados: ' + $remotes.Count)
$tracked = @(& git.exe ls-files) | Where-Object { $_ -match '(^|/)(keys\.json|revoked\.json|ADMIN_SETUP_CODE\.txt|admin_auth\.json|\.env)$|\.(key|pem|pfx|p12)$' }
if ($tracked.Count) { Fail ('ficheiros sensiveis versionados: ' + ($tracked -join ', ')) }
Write-Host '  nenhum ficheiro de credenciais esta versionado'
Write-Host ('  hook pre-push que bloqueia push: ' + (Test-Path (Join-Path $Root '.git\hooks\pre-push')))
Write-Host 'Concluido. Regista em COORDINATION.md.'
