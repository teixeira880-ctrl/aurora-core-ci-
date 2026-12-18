# Ferramentas da Aurora Unified (SEM ciclo de vida). O lançador oficial é C:\AuroraAPI\AURORA.ps1.
#   Aqui:  install (diagnóstico só-leitura) | keys | bench | restore-core (repõe ficheiros do núcleo; não reinicia nada)
#   Arranque/paragem/estado/testes/rollback/restart  ->  C:\AuroraAPI\AURORA.ps1 (este ficheiro reencaminha-os).
param([Parameter(Position=0, Mandatory=$true)][string]$cmd,
      [Parameter(ValueFromRemainingArguments=$true)]$rest)
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
# ValueFromRemainingArguments pode vir $null ou com elementos $null/vazios: nunca os reencaminhar (um '' viraria um argumento vazio no control.py)
$rest = @(@($rest) | Where-Object { $null -ne $_ -and "$_".Length -gt 0 })
$root = Split-Path $here -Parent
if ($cmd -in @('start','stop','restart','status','test','update','rollback')) {
    Write-Host "[aurora_unified] '$cmd' é gerido pelo lançador oficial; a reencaminhar para $root\AURORA.ps1" -ForegroundColor Yellow
    # reencaminhar -Switch / -Param valor para o oficial como PARAMETROS (um array splat passaria "-Yes" como texto posicional)
    $fw = @{}; $i = 0
    while ($i -lt $rest.Count) {
        $a = [string]$rest[$i]
        if ($a -match '^-[A-Za-z]+$') {
            $name = $a.Substring(1)
            if (($i + 1) -lt $rest.Count -and ([string]$rest[$i + 1]) -notmatch '^-[A-Za-z]+$' -and $name -in @('Backup')) { $fw[$name] = [string]$rest[$i + 1]; $i += 2 } else { $fw[$name] = $true; $i += 1 }
        } else { Write-Host "[aurora_unified] argumento ignorado: $a"; $i += 1 }
    }
    & (Join-Path $root 'AURORA.ps1') $cmd @fw
    exit $LASTEXITCODE
}
if ($cmd -notin @('install','keys','bench','restore-core')) { Write-Host "Comando desconhecido: $cmd (install|keys|bench|restore-core, ou os do lançador oficial)"; exit 2 }
$py = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { Write-Host "Python do ambiente .venv não encontrado: $py"; exit 1 }
& $py -B (Join-Path $here 'control.py') $cmd @rest
exit $LASTEXITCODE
