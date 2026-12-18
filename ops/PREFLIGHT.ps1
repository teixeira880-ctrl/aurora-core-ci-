# PREFLIGHT.ps1 - verificacoes SO DE LEITURA antes da janela de integracao (nao altera, nao reinicia nada).
# ASCII; Windows PowerShell 5.1.   Uso:  .\ops\PREFLIGHT.ps1 [-QuietMinutes 15] [-Json]
# 1) sintaxe de todos os .ps1 (parser do PowerShell)   2) sintaxe de todos os .py de server, aurora_unified e rc575 (ast, sem importar nem gravar .pyc)
# 3) JSON em ops\   4) as outras sessoes ja pararam? (ultima escrita em codigo vs QuietMinutes)   5) estado do repo aninhado do rc575
# Saida: reports\official\preflight_<ts>.json. Codigo de saida 0 = tudo OK e QUIETO; 1 = erro de sintaxe/JSON; 3 = sintaxe OK mas ha escrita recente (janela NAO aberta).
[CmdletBinding()]
param([int]$QuietMinutes = 15, [switch]$Json)
$ErrorActionPreference = 'Stop'
$Ops = Split-Path -Parent $MyInvocation.MyCommand.Path
$Root = Split-Path -Parent $Ops
$cfg = Get-Content (Join-Path $Ops 'aurora.config.json') -Raw | ConvertFrom-Json
$Py = [string]$cfg.core_python
if (-not (Test-Path $Py)) { $Py = Join-Path $Root '.venv\Scripts\python.exe' }
$skip = '\\(\.git|\.venv|\.venv-vision|__pycache__|node_modules|backups|archive|\.runtime|data|logs|reports|results)\\'

# 1) PowerShell
$ps = @(Get-ChildItem $Root -Recurse -File -Filter *.ps1 -ErrorAction SilentlyContinue | Where-Object { $_.FullName -notmatch $skip })
$psErr = @()
foreach ($f in $ps) {
    $tokens = $null; $errs = $null
    [void][System.Management.Automation.Language.Parser]::ParseFile($f.FullName, [ref]$tokens, [ref]$errs)
    foreach ($e in @($errs)) { $psErr += [pscustomobject]@{ file = $f.FullName.Substring($Root.Length + 1); line = $e.Extent.StartLineNumber; msg = $e.Message } }
}

# 2) Python (ast.parse: nao executa nem importa; PYTHONDONTWRITEBYTECODE)
$pyScript = Join-Path $env:TEMP ('aurora_pycheck_' + [guid]::NewGuid().ToString('N') + '.py')
$pyCode = @'
import ast, json, os, re, sys
root = sys.argv[1]
skip = re.compile(r"[\\/](\.git|\.venv|\.venv-vision|__pycache__|node_modules|backups|archive|\.runtime|data|logs|reports|results)([\\/]|$)")
res = {"checked": 0, "errors": []}
for base in ("server", "aurora_unified", "experimental/rc575", "learning", "knowledge", "engines"):
    for d, ds, fs in os.walk(os.path.join(root, base)):
        ds[:] = [x for x in ds if not skip.search(os.path.join(d, x))]
        for f in fs:
            if f.endswith(".py"):
                p = os.path.join(d, f)
                try:
                    ast.parse(open(p, "rb").read(), p); res["checked"] += 1
                except SyntaxError as e:
                    res["errors"].append({"file": os.path.relpath(p, root), "line": e.lineno, "msg": str(e.msg)})
print(json.dumps(res))
'@
[System.IO.File]::WriteAllText($pyScript, $pyCode, (New-Object System.Text.UTF8Encoding($false)))
$env:PYTHONDONTWRITEBYTECODE = '1'
$pyRaw = & $Py -I -B $pyScript $Root 2>&1 | Out-String
Remove-Item $pyScript -Force -ErrorAction SilentlyContinue
try { $pyRes = $pyRaw | ConvertFrom-Json } catch { $pyRes = [pscustomobject]@{ checked = 0; errors = @([pscustomobject]@{ file = '(verificador)'; line = 0; msg = $pyRaw.Trim() }) } }

# 3) JSON
$jsonErr = @()
foreach ($f in @(Get-ChildItem $Ops -Filter *.json -File)) {
    try { $null = Get-Content $f.FullName -Raw | ConvertFrom-Json } catch { $jsonErr += [pscustomobject]@{ file = 'ops\' + $f.Name; msg = $_.Exception.Message } }
}

# 4) Sessoes quietas? (ultima escrita em codigo/documentos das zonas partilhadas)
$zones = @('server', 'aurora_unified', 'experimental\rc575', 'gateway', 'ops', 'docs', 'knowledge', 'learning') | ForEach-Object { Join-Path $Root $_ } | Where-Object { Test-Path $_ }
$ext = '\.(py|ps1|json|md|js|cjs|html|css|txt|yml|yaml|cs|csproj)$'
$recent = @(foreach ($z in $zones) {
    Get-ChildItem $z -Recurse -File -Force -ErrorAction SilentlyContinue |
        Where-Object { $_.FullName -notmatch $skip -and $_.Name -match $ext -and $_.FullName -notmatch '\\experimental\\rc575\\learning\\' } |
        ForEach-Object { [pscustomobject]@{ Path = $_.FullName.Substring($Root.Length + 1); Time = $_.LastWriteTime } }
}) | Sort-Object Time -Descending | Select-Object -First 8
$newest = if ($recent.Count -gt 0) { $recent[0].Time } else { $null }
$ageMin = if ($newest) { [math]::Round(((Get-Date) - $newest).TotalMinutes, 1) } else { $null }
$quiet = ($null -eq $ageMin) -or ($ageMin -ge $QuietMinutes)

# 5) repo aninhado rc575
$nested = $null
$ng = Join-Path $Root 'experimental\rc575\.git'
if (Test-Path $ng) {
    $nested = [pscustomobject]@{ head = (& git.exe -C (Join-Path $Root 'experimental\rc575') rev-parse --short HEAD 2>$null); branch = (& git.exe -C (Join-Path $Root 'experimental\rc575') rev-parse --abbrev-ref HEAD 2>$null); pending = @(& git.exe -C (Join-Path $Root 'experimental\rc575') status --porcelain 2>$null).Count }
}
$rootGit = Test-Path (Join-Path $Root '.git')

$ok = ($psErr.Count -eq 0 -and @($pyRes.errors).Count -eq 0 -and $jsonErr.Count -eq 0)
$rep = [pscustomobject]@{
    ts = (Get-Date).ToString('s'); version_file = (Get-Content (Join-Path $Root 'VERSION') -Raw).Trim()
    powershell = [pscustomobject]@{ files = $ps.Count; errors = $psErr }
    python = [pscustomobject]@{ files = $pyRes.checked; errors = @($pyRes.errors) }
    json = [pscustomobject]@{ errors = $jsonErr }
    quiet = [pscustomobject]@{ quiet_minutes_required = $QuietMinutes; minutes_since_last_write = $ageMin; ok = $quiet; latest = @($recent | ForEach-Object { [pscustomobject]@{ path = $_.Path; time = $_.Time.ToString('s') } }) }
    rc575_nested_repo = $nested; root_git_initialised = $rootGit
    syntax_ok = $ok
}
$outDir = Join-Path $Root 'reports\official'
New-Item -ItemType Directory -Force -Path $outDir | Out-Null
$out = Join-Path $outDir ('preflight_' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.json')
[System.IO.File]::WriteAllText($out, ($rep | ConvertTo-Json -Depth 8), (New-Object System.Text.UTF8Encoding($false)))
if ($Json) { Write-Host ($rep | ConvertTo-Json -Depth 8) }
else {
    Write-Host ("PowerShell: " + $ps.Count + " ficheiros, " + $psErr.Count + " erro(s)")
    Write-Host ("Python:     " + $pyRes.checked + " ficheiros, " + @($pyRes.errors).Count + " erro(s) de sintaxe")
    Write-Host ("JSON ops:   " + $jsonErr.Count + " erro(s)")
    foreach ($e in $psErr) { Write-Host ("  PS  " + $e.file + ":" + $e.line + "  " + $e.msg) -ForegroundColor Red }
    foreach ($e in @($pyRes.errors)) { Write-Host ("  PY  " + $e.file + ":" + $e.line + "  " + $e.msg) -ForegroundColor Red }
    foreach ($e in $jsonErr) { Write-Host ("  JSON " + $e.file + "  " + $e.msg) -ForegroundColor Red }
    if ($null -ne $ageMin) { Write-Host ("Ultima escrita em codigo/docs partilhados: ha " + $ageMin + " min (" + $recent[0].Path + ")") } else { Write-Host 'Sem ficheiros de codigo encontrados.' }
    if ($quiet) { Write-Host ("QUIETO: >= " + $QuietMinutes + " min sem escritas. Isto NAO prova que a outra sessao terminou: pedir a confirmacao escrita em docs\COORDINATION.md (secao 10).") -ForegroundColor Green }
    else { Write-Host ("ATIVO: houve escritas ha menos de " + $QuietMinutes + " min. Janela NAO aberta; nao reiniciar.") -ForegroundColor Yellow }
    if ($nested) { Write-Host ("rc575 (repo aninhado): " + $nested.branch + " @ " + $nested.head + ", " + $nested.pending + " alteracoes por submeter - preservadas, nao tocadas") }
    Write-Host ("Git na raiz: " + $(if ($rootGit) { 'inicializado' } else { 'ainda nao' }))
    Write-Host ("Relatorio: " + $out)
}
if (-not $ok) { exit 1 }
if (-not $quiet) { exit 3 }
exit 0
