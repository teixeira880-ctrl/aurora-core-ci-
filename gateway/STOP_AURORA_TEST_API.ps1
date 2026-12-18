# Stops ONLY the gateway process recorded in data\gateway.pid. Never stops Aurora (port 8000) or Ollama.
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$PidFile = Join-Path $Root 'data\gateway.pid'
if (-not (Test-Path $PidFile)) { Write-Host 'Gateway not running (no pid file).'; exit 0 }
$id = [int](Get-Content $PidFile)
$proc = Get-CimInstance Win32_Process -Filter "ProcessId=$id" -ErrorAction SilentlyContinue
if (-not $proc) { Remove-Item $PidFile -Force; Write-Host 'Process already gone; pid file removed.'; exit 0 }
if ($proc.CommandLine -notlike '*run_gateway.py*') {
    Remove-Item $PidFile -Force
    throw "PID $id is not the gateway (command line does not match). Nothing stopped."
}
$owns = Get-NetTCPConnection -LocalPort 8001 -State Listen -OwningProcess $id -ErrorAction SilentlyContinue
if (-not $owns) { Write-Warning "PID $id is the gateway script but does not own port 8001; stopping it anyway." }
Stop-Process -Id $id -Force
Remove-Item $PidFile -Force
Write-Host "Gateway stopped (PID $id)."
