# Aurora Unified API (stack: núcleo 8000 + worker 8002 + gateway 8001) - install. Idempotente. Não inicia o Cloudflare Tunnel.
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$py = Join-Path (Split-Path $here -Parent) '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { Write-Host "Python do ambiente .venv não encontrado: $py"; exit 1 }
& $py -B (Join-Path $here 'control.py') install @args
exit $LASTEXITCODE
