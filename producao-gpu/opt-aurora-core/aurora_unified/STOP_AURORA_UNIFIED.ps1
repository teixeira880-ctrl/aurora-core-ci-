# DESCONTINUADO como lançador: reencaminha para o lançador oficial C:\AuroraAPI\AURORA.ps1 (stop). Não inicia nada por si.
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Write-Host "[aurora_unified] use C:\AuroraAPI\AURORA.ps1 stop; a reencaminhar." -ForegroundColor Yellow
& (Join-Path (Split-Path $here -Parent) 'AURORA.ps1') stop @args
exit $LASTEXITCODE
