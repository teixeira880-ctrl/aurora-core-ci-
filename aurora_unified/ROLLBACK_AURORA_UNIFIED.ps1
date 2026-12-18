# DESCONTINUADO como lançador: reencaminha para o lançador oficial C:\AuroraAPI\AURORA.ps1 (rollback). Não inicia nada por si.
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Write-Host "[aurora_unified] use C:\AuroraAPI\AURORA.ps1 rollback; a reencaminhar." -ForegroundColor Yellow
& (Join-Path (Split-Path $here -Parent) 'AURORA.ps1') rollback @args
exit $LASTEXITCODE
