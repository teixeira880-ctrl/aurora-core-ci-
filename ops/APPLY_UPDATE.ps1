# APPLY_UPDATE.ps1 - aplica o codigo novo SEM reinstalar: verifica a integridade, reinicia SO o supervisor e o icone (os motores nao sao tocados),
# mostra o que esta a correr (processos antigos adotaveis) e, se pedido, desliga-os de forma controlada.
#   .\ops\APPLY_UPDATE.ps1                              verifica + reinicia supervisor/icone + relatorio dos processos antigos (nada e desligado)
#   .\ops\APPLY_UPDATE.ps1 -ShutdownLegacy              + desliga de forma controlada core/gateway/worker e o cloudflared da Aurora (Ollama fica)
#   .\ops\APPLY_UPDATE.ps1 -ShutdownLegacy -IncludeOllama   + desliga tambem o Ollama (so se for dedicado a Aurora)
# Nao cria chaves, nao cria tunel, nao apaga nada. Processos de outras aplicacoes nao sao tocados.
[CmdletBinding()]
param([switch]$ShutdownLegacy, [switch]$IncludeOllama, [switch]$NoValidate)
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8; $OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
$Root = Split-Path -Parent $PSScriptRoot
$Py = Join-Path $Root '.venv\Scripts\python.exe'; $Pyw = Join-Path $Root '.venv\Scripts\pythonw.exe'
function Step($m) { Write-Host ('== ' + $m) -ForegroundColor Cyan }
function Fail($m) { Write-Host ('ERRO: ' + $m) -ForegroundColor Red; exit 1 }
Set-Location $Root

Step 'Integridade (SHA-256 contra ops\integrity_manifest.sha256)'
$bad = @(); $n = 0
foreach ($l in (Get-Content (Join-Path $Root 'ops\integrity_manifest.sha256') -Encoding UTF8)) {
  if ($l -notmatch '^([0-9a-fA-F]{64})\s+(.+)$') { continue }
  $p = Join-Path $Root ($Matches[2] -replace '/', '\'); $n++
  if (-not (Test-Path $p) -or (Get-FileHash $p -Algorithm SHA256).Hash -ne $Matches[1].ToUpper()) { $bad += $Matches[2] }
}
if ($bad.Count) { Fail ('ficheiros que nao conferem: ' + ($bad -join ', ')) }
Write-Host ('  ' + $n + ' ficheiros conferem')

Step 'Reiniciar SO o supervisor e o icone (os motores nao sao tocados)'
$mine = @(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and $_.CommandLine -match 'supervisor\.(service|tray|launcher)' -and $_.Name -match '^pythonw?\.exe$' })   # o venv cria 2 processos por arranque (stub + python real): apanhar os dois pela linha de comando
foreach ($p in $mine) { Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 2
& $Pyw -m supervisor.launcher --no-open
$ok = $false
for ($i = 0; $i -lt 40; $i++) { try { if ((Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:8090/health' -TimeoutSec 2).StatusCode -eq 200) { $ok = $true; break } } catch {}; Start-Sleep -Milliseconds 500 }
if (-not $ok) { Fail 'o supervisor nao ficou online; ver aurora_unified\logs\supervisor.out' }
Write-Host '  supervisor online em http://127.0.0.1:8090'
Start-Sleep -Seconds 3
$tl = Join-Path $Root 'aurora_unified\logs\tray.out'
if (Test-Path $tl) { Write-Host '  tray.out (ultimas linhas):'; Get-Content $tl -Tail 4 -Encoding UTF8 | ForEach-Object { Write-Host ('    ' + $_) } } else { Write-Host '  AVISO: tray.out nao existe (o icone nao chegou a arrancar)' -ForegroundColor Yellow }

Step 'Processos da Aurora que o supervisor consegue adotar'
& $Py -m supervisor.cli legacy-report
if ($ShutdownLegacy) {
  Step 'Desligar de forma controlada (autorizado por si)'
  if ($IncludeOllama) { & $Py -m supervisor.cli legacy-shutdown --ollama } else { & $Py -m supervisor.cli legacy-shutdown }
  if ($LASTEXITCODE -ne 0) { Fail 'o desligar controlado falhou; ver acima' }
}
if (-not $NoValidate) { Step 'Validacao'; & $Py -m supervisor.validate }
Write-Host ''; Write-Host 'Concluido.'
