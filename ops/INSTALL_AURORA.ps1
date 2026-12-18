<#
 AURORA - instalação consolidada (idempotente e reversível). Corre como o teu utilizador normal (NÃO precisa de administrador).
   .\ops\INSTALL_AURORA.ps1                  valida, faz backup, instala/repara, arranca SÓ supervisor+ícone, abre a dashboard
   .\ops\INSTALL_AURORA.ps1 -NoOpen          idem, sem abrir o browser
   .\ops\INSTALL_AURORA.ps1 -Status          mostra o estado, sem alterar nada
   .\ops\INSTALL_AURORA.ps1 -Uninstall       remove tarefa, atalho e manifesto (dados, chaves e backups NÃO são tocados)
   .\ops\INSTALL_AURORA.ps1 -Uninstall -PurgeSecrets   remove também as credenciais internas do Credential Manager
 NÃO arranca motores, NÃO cria túnel, NÃO revoga nem cria chaves. Em falha a meio, desfaz o que criou (rollback) e escreve o relatório.
 Relatório: reports\install-AAAAMMDD-HHMMSS.txt
#>
[CmdletBinding()]
param([switch]$Uninstall, [switch]$PurgeSecrets, [switch]$Status, [switch]$NoOpen)
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8; $OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
function Write-Utf8NoBom($Path, $Text) { [System.IO.File]::WriteAllText($Path, $Text, (New-Object System.Text.UTF8Encoding($false))) }
$Root = Split-Path -Parent $PSScriptRoot
$TaskName = 'Aurora Supervisor'
$Manifest = Join-Path $Root 'ops\install_manifest.json'
$Desktop = [Environment]::GetFolderPath('Desktop')
$Lnk = Join-Path $Desktop 'AURORA.lnk'
$Py = Join-Path $Root '.venv\Scripts\python.exe'
$Pyw = Join-Path $Root '.venv\Scripts\pythonw.exe'
$Ico = Join-Path $Root 'dashboard\aurora.ico'
$Stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$ReportDir = Join-Path $Root 'reports'; New-Item -ItemType Directory -Force -Path $ReportDir | Out-Null
$Report = Join-Path $ReportDir "install-$Stamp.txt"
$Log = New-Object System.Collections.Generic.List[string]
function Say($m) { Write-Host $m; $Log.Add($m) }
function Ok($m) { Write-Host "  [OK] $m" -ForegroundColor Green; $Log.Add("  [OK] $m") }
function Warn($m) { Write-Host "  [!]  $m" -ForegroundColor Yellow; $Log.Add("  [!]  $m") }
function Fail($m) { Write-Host "  [X]  $m" -ForegroundColor Red; $Log.Add("  [X]  $m") }
function Save-Report { $Log | Set-Content -Path $Report -Encoding UTF8 }

if ($Status) {
  Say "Estado da instalação Aurora:"
  $t = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
  Say ("  tarefa '$TaskName': " + $(if ($t) { $t.State } else { 'não instalada' }))
  Say ("  atalho AURORA: " + $(if (Test-Path $Lnk) { $Lnk } else { 'não existe' }))
  Say ("  manifesto: " + $(if (Test-Path $Manifest) { 'sim' } else { 'não' }))
  if (Test-Path $Py) { & $Py -B (Join-Path $Root 'supervisor\cli.py') status }
  try { Invoke-RestMethod 'http://127.0.0.1:8090/health' -TimeoutSec 2 | Out-Null; Say "  supervisor: a correr" } catch { Say "  supervisor: parado" }
  return
}

if ($Uninstall) {
  Say "A remover a instalação Aurora (dados, chaves e backups ficam intactos)..."
  $t = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
  if ($t) { Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false; Ok "tarefa removida" } else { Say "  tarefa já não existia" }
  if (Test-Path $Lnk) { Remove-Item $Lnk -Force; Ok "atalho removido" }
  if (Test-Path $Manifest) { Remove-Item $Manifest -Force; Ok "manifesto removido" }
  if ($PurgeSecrets) { & $Py -B (Join-Path $Root 'supervisor\cli.py') purge-secrets | Out-Null; Ok "credenciais internas removidas do Credential Manager" }
  Say "Nota: o supervisor em execução não foi parado (ícone da bandeja → «Encerrar completamente a infraestrutura»)."
  Save-Report; return
}

$created = New-Object System.Collections.Generic.List[string]     # para rollback
try {
  Say "AURORA - instalação consolidada ($Stamp)"
  # 1. sintaxe de todos os scripts PowerShell de ops\ (parser oficial do PowerShell)
  $bad = 0
  foreach ($f in Get-ChildItem (Join-Path $Root 'ops') -Filter *.ps1) {
    $tokens = $null; $errs = $null
    [void][System.Management.Automation.Language.Parser]::ParseFile($f.FullName, [ref]$tokens, [ref]$errs)
    if ($errs.Count -gt 0) { $bad++; Fail ("sintaxe " + $f.Name + ": " + $errs[0].Message + " (linha " + $errs[0].Extent.StartLineNumber + ")") } else { Ok ("sintaxe válida: " + $f.Name) }
  }
  if ($bad -gt 0) { throw "Há scripts com erros de sintaxe; nada foi instalado." }

  # 2. ficheiros necessários + integridade SHA-256 (ops\integrity_manifest.sha256: 'hash  caminho_relativo')
  if (-not (Test-Path $Py)) { throw "Não encontrei $Py (ambiente .venv)." }
  if (-not (Test-Path $Pyw)) { throw "Não encontrei $Pyw (pythonw) no .venv." }
  $im = Join-Path $Root 'ops\integrity_manifest.sha256'
  if (Test-Path $im) {
    $diff = 0; $n = 0
    foreach ($l in Get-Content $im) {
      if ($l -notmatch '^([0-9a-fA-F]{64})\s+(.+)$') { continue }
      $n++; $p = Join-Path $Root ($Matches[2] -replace '/', '\')
      if (-not (Test-Path $p)) { $diff++; Fail "em falta: $($Matches[2])"; continue }
      if ((Get-FileHash $p -Algorithm SHA256).Hash.ToLower() -ne $Matches[1].ToLower()) { $diff++; Fail "alterado: $($Matches[2])" }
    }
    if ($diff -gt 0) { throw "$diff de $n ficheiros não coincidem com o manifesto de integridade." } else { Ok "integridade SHA-256: $n ficheiros conferem" }
  } else { Warn "ops\integrity_manifest.sha256 não encontrado: integridade não verificada" }

  # 3. ambientes Python e dependências (o Python global NÃO é assumido)
  $dep = (& $Py -B (Join-Path $Root 'supervisor\cli.py') deps) | ConvertFrom-Json
  foreach ($d in $dep) { if ($d.ok) { Ok ("python " + $d.component + ": " + $d.python) } else { Fail ("python " + $d.component + ": " + $d.python + " em falta=" + ($d.missing -join ',')) } }
  if ($dep | Where-Object { -not $_.ok }) { throw "Dependências em falta (corrige com: .venv\Scripts\python.exe -m pip install fastapi uvicorn httpx psutil)." }
  & $Py -B (Join-Path $Root 'supervisor\cli.py') check-deps | Out-Null
  if ($LASTEXITCODE -ne 0) { throw "O .venv que corre o supervisor não tem fastapi/uvicorn/httpx/psutil." }

  # 4. portas e processos (só leitura; nada é terminado)
  foreach ($port in 8000, 8001, 8002, 8090, 11434) {
    $c = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($c) { $pr = Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue; $a = if ($c.LocalAddress -in '127.0.0.1', '::1') { 'localhost' } else { 'EXPOSTA em ' + $c.LocalAddress }; Say ("  porta $port : " + $pr.ProcessName + " (pid " + $c.OwningProcess + ", " + $a + ")") } else { Say "  porta $port : livre" }
  }
  $cf = Get-Process cloudflared -ErrorAction SilentlyContinue
  if ($cf) { Warn "cloudflared em execução (pid $($cf.Id -join ',')). Não foi tocado." }

  # 5. backup leve verificado antes de alterar (dados + ficheiros que o instalador usa)
  $bk = Join-Path $Root "backups\install-$Stamp"; New-Item -ItemType Directory -Force -Path $bk | Out-Null
  foreach ($rel in 'aurora_unified\data', 'dashboard\index.html', 'server\admin_api.py', 'ops') { $src = Join-Path $Root $rel; if (Test-Path $src) { $dst = Join-Path $bk $rel; New-Item -ItemType Directory -Force -Path (Split-Path $dst) | Out-Null; Copy-Item $src $dst -Recurse -Force } }
  $nb = 0; foreach ($f in Get-ChildItem $bk -Recurse -File) { $rel = $f.FullName.Substring($bk.Length); $o = Join-Path $Root $rel; $live = ($rel -like '*\gateway.json') -or ($rel -like '*\usage\*') -or ($rel -like '*\control\*'); if (-not $live -and (Test-Path $o) -and ((Get-FileHash $o).Hash -ne (Get-FileHash $f.FullName).Hash)) { throw "backup não confere: $rel" }; $nb++ }
  Ok "backup verificado: $nb ficheiros em $bk"

  # 6. credenciais internas no Credential Manager (criadas só se não existirem; nunca mostradas)
  $r = (& $Py -B (Join-Path $Root 'supervisor\cli.py') init-secrets) | ConvertFrom-Json
  if ($r.created.Count -gt 0) { $created.Add('secrets') }
  Ok ("credenciais internas: presentes=" + ($r.present -join ','))

  # 7. modo inicial MANUAL (só se ainda não houver configuração)
  $cfg = Join-Path $Root 'aurora_unified\data\supervisor.json'
  if (-not (Test-Path $cfg)) { Write-Utf8NoBom $cfg '{"startup_mode": "manual"}'; $created.Add('cfg'); Ok "modo de arranque inicial: MANUAL" } else { Ok "configuração do supervisor já existe (mantida)" }

  # 8. tarefa agendada (ao iniciar sessão, oculta, sem limite, reinicia se falhar)
  $action = New-ScheduledTaskAction -Execute $Pyw -Argument '-m supervisor.launcher --no-open' -WorkingDirectory $Root
  $trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
  $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -Hidden
  $principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
  $had = [bool](Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue)
  Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Description 'Supervisor permanente da Aurora (dashboard + ícone da bandeja). Não arranca motores a menos que o modo de arranque o peça.' -Force | Out-Null
  if (-not $had) { $created.Add('task') }
  Ok "tarefa '$TaskName' registada (ao iniciar sessão, oculta)"

  # 9. atalho AURORA
  $ws = New-Object -ComObject WScript.Shell
  $s = $ws.CreateShortcut($Lnk); $hadL = Test-Path $Lnk
  $s.TargetPath = $Pyw; $s.Arguments = '-m supervisor.launcher --open'; $s.WorkingDirectory = $Root; $s.IconLocation = $Ico; $s.WindowStyle = 7; $s.Description = 'Iniciar a infraestrutura Aurora e abrir a dashboard'; $s.Save()
  if (-not $hadL) { $created.Add('lnk') }
  Ok "atalho criado: $Lnk"

  # 10. manifesto de instalação
  [ordered]@{ installed = (Get-Date).ToString('s'); root = $Root; task = $TaskName; shortcut = $Lnk; python = $Py; backup = $bk; user = "$env:USERDOMAIN\$env:USERNAME"; note = 'dados, chaves de clientes e backups não são geridos pelo instalador' } | ConvertTo-Json | ForEach-Object { Write-Utf8NoBom $Manifest $_ }
  Ok "manifesto de instalação gravado"

  # 11. arrancar SÓ supervisor + ícone e confirmar
  Push-Location $Root; try { & $Py -B -m supervisor.launcher --no-open | Out-Null } finally { Pop-Location }
  $up = $false; for ($i = 0; $i -lt 20 -and -not $up; $i++) { Start-Sleep -Milliseconds 500; try { $h = Invoke-RestMethod 'http://127.0.0.1:8090/health' -TimeoutSec 2; $up = $h.ok } catch {} }
  if (-not $up) { throw "O supervisor não respondeu em http://127.0.0.1:8090 (ver aurora_unified\logs\supervisor.out)." }
  Ok "supervisor ONLINE em http://127.0.0.1:8090 (motores NÃO arrancados)"
  Start-Sleep -Seconds 3
  $procs = @(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and $_.Name -match '^pythonw?\.exe$' })
  $svp = @($procs | Where-Object { $_.CommandLine -match 'supervisor\.service' }); $trp = @($procs | Where-Object { $_.CommandLine -match 'supervisor\.tray' })
  if ($svp.Count) { Ok "supervisor em execução (sem janela)" } else { Warn "não detetei o processo do supervisor" }
  if ($trp.Count) { Ok "ícone da bandeja em execução" } else { Warn "o ícone da bandeja NÃO está em execução; ver aurora_unified\logs\tray.out" }
  if (-not $NoOpen) { Start-Process 'http://127.0.0.1:8090' }
  Say ""
  Say "Concluído. Dashboard: http://127.0.0.1:8090 · Relatório: $Report"
  Say "Primeira utilização: o código de configuração da palavra-passe está em aurora_unified\data\ADMIN_SETUP_CODE.txt (só neste computador)."
  Save-Report
}
catch {
  Fail ("FALHA: " + $_.Exception.Message)
  Say "A desfazer (rollback) o que esta execução criou..."
  if ($created -contains 'task') { Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue; Ok "tarefa removida" }
  if ($created -contains 'lnk' -and (Test-Path $Lnk)) { Remove-Item $Lnk -Force; Ok "atalho removido" }
  if ($created -contains 'cfg') { Remove-Item (Join-Path $Root 'aurora_unified\data\supervisor.json') -Force -ErrorAction SilentlyContinue }
  if (Test-Path $Manifest) { Remove-Item $Manifest -Force }
  Say "Rollback concluído. Dados, chaves, backups e processos existentes não foram alterados. Relatório: $Report"
  Save-Report; exit 1
}
