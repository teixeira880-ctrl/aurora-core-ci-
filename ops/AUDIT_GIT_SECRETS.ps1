# AUDIT_GIT_SECRETS.ps1 - auditoria de segredos/dados pessoais no Git ANTES de qualquer publicacao. So leitura.
# Modos:  -Mode Staged   (o que esta em stage)   -Mode Tree   (ficheiros atuais, incluindo nao seguidos)   -Mode History  (todos os commits)
# NUNCA imprime nem grava o valor encontrado: so regra, ficheiro, linha e commit. Sai com 2 se houver HIGH, 1 se MED, 0 caso contrario.
# ASCII; compativel com Windows PowerShell 5.1. Requer repositorio Git em -Root.
[CmdletBinding()]
param(
    [ValidateSet('Staged', 'Tree', 'History')][string]$Mode = 'Tree',
    [string]$Root = (Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path))
)
$ErrorActionPreference = 'Continue'
if (-not (Test-Path (Join-Path $Root '.git'))) { Write-Host 'Sem repositorio Git em ' $Root; exit 3 }
$RepDir = Join-Path $Root 'reports\official'
if (-not (Test-Path $RepDir)) { New-Item -ItemType Directory -Force -Path $RepDir | Out-Null }

# (sem aspas nem $ nos padroes, para passarem intactos ao git.exe no PowerShell 5.1)
$Rules = @(
    @{ Sev = 'HIGH'; Name = 'chave cpk_ da Unified'; Rx = 'cpk_[A-Za-z0-9_-]{16,}'; I = $false },
    @{ Sev = 'HIGH'; Name = 'chave estilo sk-'; Rx = 'sk-[A-Za-z0-9_-]{20,}'; I = $false },
    @{ Sev = 'HIGH'; Name = 'token GitHub'; Rx = 'gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}'; I = $false },
    @{ Sev = 'HIGH'; Name = 'chave AWS'; Rx = 'AKIA[0-9A-Z]{16}'; I = $false },
    @{ Sev = 'HIGH'; Name = 'chave privada'; Rx = '-----BEGIN [A-Z ]*PRIVATE KEY-----'; I = $false },
    @{ Sev = 'HIGH'; Name = 'IBAN PT'; Rx = 'PT50[0-9]{21}'; I = $false },
    @{ Sev = 'HIGH'; Name = 'AURORA_*KEY atribuida'; Rx = 'AURORA(_[A-Z]+)*_KEY[[:space:]]*[=:][[:space:]]*.?[A-Za-z0-9_-]{16,}'; I = $false },
    @{ Sev = 'MED'; Name = 'Bearer com token'; Rx = 'Bearer [A-Za-z0-9._-]{24,}'; I = $false },
    @{ Sev = 'MED'; Name = 'segredo atribuido'; Rx = '(api[_-]?key|secret|token|passw(or)?d)[A-Za-z_]*.{0,4}[:=].{0,3}[A-Za-z0-9/+_-]{16,}'; I = $true },
    @{ Sev = 'LOW'; Name = 'endereco de email'; Rx = '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+[.][A-Za-z]{2,}'; I = $false },
    @{ Sev = 'LOW'; Name = 'telefone PT'; Rx = '([+]351[ ]?)?9[1236][0-9][ ]?[0-9]{3}[ ]?[0-9]{3}'; I = $false }
)
$NameRx = '(^|/)(\.env[^/]*|keys\.json|[^/]*validation_ledger[^/]*|gateway\.pid|[^/]*\.(pem|pfx|p12|key|sqlite3?|db|gguf|safetensors))$'

$findings = New-Object System.Collections.ArrayList
function Add-Finding($sev, $rule, $path, $line, $rev) {
    [void]$findings.Add([pscustomobject]@{ severity = $sev; rule = $rule; path = $path; line = $line; commit = $rev })
}
function Run-Grep($rule, $revArg) {
    $a = @('-C', $Root, '--no-optional-locks', 'grep', '-I', '-n', '-E')
    if ($rule.I) { $a += '-i' }
    if ($Mode -eq 'Staged') { $a += '--cached' } elseif ($Mode -eq 'Tree') { $a += '--untracked' }
    $a += @('-e', $rule.Rx)
    if ($revArg) { $a += $revArg }
    $lines = & git @a 2>$null
    foreach ($l in @($lines)) {
        if (-not $l) { continue }
        if ($revArg) { $parts = $l.Split(':', 4); if ($parts.Count -lt 3) { continue }; Add-Finding $rule.Sev $rule.Name $parts[1] $parts[2] $revArg.Substring(0, 10) }
        else { $parts = $l.Split(':', 3); if ($parts.Count -lt 2) { continue }; Add-Finding $rule.Sev $rule.Name $parts[0] $parts[1] $null }
    }
}

Write-Host ("Auditoria Git - modo " + $Mode + " - " + $Root)
if ($Mode -eq 'History') {
    $revs = @(& git -C $Root --no-optional-locks rev-list --all 2>$null)
    Write-Host ("  commits a analisar: " + $revs.Count)
    foreach ($rv in $revs) { foreach ($r in $Rules) { Run-Grep $r $rv } }
    $names = @(& git -C $Root --no-optional-locks log --all --name-only --pretty=format: 2>$null | Where-Object { $_ } | Sort-Object -Unique)
}
else {
    foreach ($r in $Rules) { Run-Grep $r $null }
    if ($Mode -eq 'Staged') { $names = @(& git -C $Root --no-optional-locks diff --cached --name-only 2>$null) }
    else { $names = @(& git -C $Root --no-optional-locks ls-files 2>$null) + @(& git -C $Root --no-optional-locks ls-files --others --exclude-standard 2>$null) }
}
# documentos/binarios: o git grep -I ignora binarios, por isso o conteudo NAO foi analisado -> rever manualmente (podem ser documentos de clientes)
$DocRx = '\.(pdf|dwg|dxf|ifc|rvt|docx?|xlsx?|pptx?|odt|ods|png|jpe?g|tiff?|bmp|webp|gif|zip|7z|rar|tar|gz|mp4|mov|wav|mp3|npy|npz|pkl|parquet)$'
foreach ($n in $names) {
    if ($n -match $NameRx) { Add-Finding 'HIGH' 'ficheiro sensivel por nome/extensao' $n 0 $null }
    elseif ($n -match $DocRx) { Add-Finding 'MED' 'documento/binario - conteudo NAO analisado' $n 0 $null }
}

# agrupar (regra, ficheiro) para o relatorio ser legivel; nunca ha valores
$groups = $findings | Group-Object severity, rule, path | ForEach-Object {
    $f = $_.Group[0]
    [pscustomobject]@{ severity = $f.severity; rule = $f.rule; path = $f.path; first_line = $f.line; first_commit = $f.commit; occurrences = $_.Count }
} | Sort-Object @{ Expression = { switch ($_.severity) { 'HIGH' { 0 } 'MED' { 1 } default { 2 } } } }, path
$high = @($groups | Where-Object { $_.severity -eq 'HIGH' }).Count
$med = @($groups | Where-Object { $_.severity -eq 'MED' }).Count
$low = @($groups | Where-Object { $_.severity -eq 'LOW' }).Count
$out = Join-Path $RepDir ('git_audit_' + $Mode + '_' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.json')
[ordered]@{ ts = (Get-Date).ToString('s'); mode = $Mode; high = $high; med = $med; low = $low; findings = $groups; note = 'valores nunca gravados; rever manualmente cada achado' } | ConvertTo-Json -Depth 5 | Set-Content -Path $out -Encoding UTF8
foreach ($g in ($groups | Where-Object { $_.severity -ne 'LOW' } | Select-Object -First 60)) { Write-Host ("  " + $g.severity + "  " + $g.rule + "  " + $g.path + ":" + $g.first_line + "  (x" + $g.occurrences + ")" + $(if ($g.first_commit) { "  commit " + $g.first_commit } else { '' })) }
Write-Host ("RESULTADO: HIGH=" + $high + "  MED=" + $med + "  LOW=" + $low + "   relatorio: " + $out)
if ($high -gt 0) { Write-Host 'BLOQUEADO: ha achados HIGH. Nao publicar. Rever e, se confirmados, remover do historico antes de qualquer remoto.' -ForegroundColor Red; exit 2 }
if ($med -gt 0) { Write-Host 'ATENCAO: achados MED a rever manualmente.' -ForegroundColor Yellow; exit 1 }
exit 0
