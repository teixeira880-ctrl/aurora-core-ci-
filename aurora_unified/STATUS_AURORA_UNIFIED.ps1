# DESCONTINUADO como lançador: reencaminha para o lançador oficial C:\AuroraAPI\AURORA.ps1 (status). Não inicia nada por si.
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Write-Host "[aurora_unified] use C:\AuroraAPI\AURORA.ps1 status; a reencaminhar." -ForegroundColor Yellow
& (Join-Path (Split-Path $here -Parent) 'AURORA.ps1') status @args
exit $LASTEXITCODE
