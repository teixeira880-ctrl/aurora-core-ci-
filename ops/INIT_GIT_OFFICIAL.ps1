# INIT_GIT_OFFICIAL.ps1 - cria o repositorio Git oficial unico em C:\AuroraAPI e importa o historico do rc575 por subarvore.
# ASCII; Windows PowerShell 5.1.
#
# POR OMISSAO SO MOSTRA O PLANO (nao altera nada). Para executar e preciso -Execute -OtherSessionsPaused, numa janela coordenada:
# o passo 3 RENOMEIA experimental\rc575 (se outra sessao estiver a escrever la, vai falhar ou perder escritas).
#
#   .\ops\INIT_GIT_OFFICIAL.ps1                                  # plano + verificacoes (so leitura)
#   .\ops\INIT_GIT_OFFICIAL.ps1 -Execute -ConfirmStaged -OtherSessionsPaused    # executa (depois de rever o resumo)
#
# Garantias: backup verificado antes; auditoria de segredos antes do 1.o commit e do historico no fim; nenhum remoto
# configurado; hook pre-push que bloqueia qualquer push; o repositorio aninhado antigo fica preservado em
# experimental\rc575.pre-subtree (nada e apagado); paridade de ficheiros verificada por SHA256.
[CmdletBinding()]
param(
    [switch]$Execute,
    [switch]$OtherSessionsPaused,
    [switch]$ConfirmStaged,   # confirma que reviu o resumo do que entra no baseline (ficheiros nao-codigo, tamanhos)
    [string]$Branch = 'lab/rc575'
)
$ErrorActionPreference = 'Stop'
$Ops = Split-Path -Parent $MyInvocation.MyCommand.Path
$Root = Split-Path -Parent $Ops
$Old = Join-Path $Root 'experimental\rc575'
$Pre = Join-Path $Root 'experimental\rc575.pre-subtree'
$Aurora = Join-Path $Root 'AURORA.ps1'
$Audit = Join-Path $Ops 'AUDIT_GIT_SECRETS.ps1'
function Fail($m) { Write-Host ("ERRO: " + $m) -ForegroundColor Red; exit 1 }
# NUNCA chamar a funcao 'Git': o PowerShell nao distingue maiusculas e uma funcao esconde o git.exe (recursao infinita).
function Invoke-GitC { & git.exe -C $Root @args; if ($LASTEXITCODE -ne 0) { throw ("git " + ($args -join ' ') + " falhou (" + $LASTEXITCODE + ")") } }

Write-Host '== Verificacoes (so leitura) =='
if (-not (Get-Command git.exe -ErrorAction SilentlyContinue)) { Fail 'git nao esta instalado.' }
$subOut = (& git.exe subtree -h 2>&1 | Out-String)
if ($subOut -match 'is not a git command') { Fail 'git subtree nao esta disponivel nesta instalacao do Git.' }
$PreFwd = $Pre -replace '\\', '/'
if (Test-Path (Join-Path $Root '.git')) { Fail 'Ja existe .git na raiz. Nada a fazer (este script so inicializa).' }
foreach ($f in @('VERSION', '.gitignore', 'AURORA.ps1', 'ops\components.json')) { if (-not (Test-Path (Join-Path $Root $f))) { Fail ("Falta " + $f) } }
if (-not (Test-Path (Join-Path $Old '.git'))) { Fail 'experimental\rc575 nao e um repositorio Git (ou ja foi movido).' }
if (Test-Path $Pre) { Fail 'experimental\rc575.pre-subtree ja existe; resolver antes.' }
$name = (& git.exe config user.name); $mail = (& git.exe config user.email)
if (-not $name -or -not $mail) { Fail 'Configure primeiro a identidade: git config --global user.name "..." e user.email "..." (nao a invento).' }
$tip = (& git.exe -C $Old rev-parse $Branch 2>$null)
if ($LASTEXITCODE -ne 0 -or -not $tip) { Fail ("Branch " + $Branch + " nao existe em rc575.") }
$count = [int](& git.exe -C $Old rev-list --count $Branch)
$dirty = @(& git.exe -C $Old status --porcelain)
Write-Host ("  rc575: branch " + $Branch + ", tip " + $tip.Substring(0, 12) + ", " + $count + " commits, " + $dirty.Count + " ficheiros alterados/nao seguidos")
$busy = @(Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -and $_.CommandLine -match 'rc575|rc58_api|rc_studio|benchmark_' -and $_.ProcessId -ne $PID })
Write-Host ("  processos a usar rc575 agora: " + $busy.Count)

Write-Host ''
Write-Host '== O que entraria no commit baseline (pre-visualizacao; nao altera o repositorio real) =='
$tmpGit = Join-Path $env:TEMP ('aurora_preview_' + [guid]::NewGuid().ToString('N'))
& git.exe init --bare -q $tmpGit
$cand = @(& git.exe --git-dir=$tmpGit --work-tree=$Root ls-files -o --exclude-standard)
$cand = @($cand | Where-Object { $_ -notlike 'experimental/rc575/*' -and $_ -ne 'experimental/rc575/' })   # o rc575 entra por subarvore, nao no baseline
$sizes = @($cand | ForEach-Object { $p = Join-Path $Root $_; if (Test-Path -PathType Leaf $p) { [pscustomobject]@{ Path = $_; Bytes = (Get-Item $p).Length } } })
$codeExt = '^\.(py|ps1|md|json|js|cjs|mjs|ts|html|css|txt|cs|csproj|sln|yml|yaml|toml|cfg|ini|sh|sql|gitignore|props|config)$'
$nonCode = @($sizes | Where-Object { [System.IO.Path]::GetExtension($_.Path) -notmatch $codeExt })
Write-Host ("  ficheiros: " + $sizes.Count + "   tamanho total: " + [math]::Round((($sizes | Measure-Object Bytes -Sum).Sum) / 1MB, 2) + " MB")
Write-Host '  15 maiores:'
foreach ($s in ($sizes | Sort-Object Bytes -Descending | Select-Object -First 15)) { Write-Host ("    " + [math]::Round($s.Bytes / 1KB) + " KB  " + $s.Path) }
Write-Host ("  ficheiros nao-codigo: " + $nonCode.Count + " (rever: podem ser documentos, plantas ou dados de clientes)")
foreach ($g in ($nonCode | Group-Object { [System.IO.Path]::GetExtension($_.Path).ToLower() } | Sort-Object Count -Descending | Select-Object -First 12)) { Write-Host ("    " + $g.Name + "  x" + $g.Count + "   ex.: " + $g.Group[0].Path) }
Remove-Item -Recurse -Force $tmpGit -ErrorAction SilentlyContinue

Write-Host ''
Write-Host '== Plano =='
Write-Host '  1. Backup verificado (AURORA.ps1 update -Yes -BackupOnly)'
Write-Host '  2. git init -b main na raiz; instalar hook pre-push que BLOQUEIA push; sem remotos'
Write-Host '  3. Renomear experimental\rc575 -> experimental\rc575.pre-subtree (preservado, ignorado pelo Git)'
Write-Host '  4. git add -A; auditoria de segredos em stage (aborta se HIGH); commit baseline'
Write-Host ("  5. git subtree add --prefix=experimental/rc575 <rc575.pre-subtree> " + $Branch + "  (sem squash: os " + $count + " commits originais mantem os hashes)")
Write-Host '  6. Verificar que o tip original e antepassado de HEAD'
Write-Host '  7. Repor o trabalho nao submetido e ficheiros ignorados (.runtime...) copiando tudo menos .git; verificar paridade SHA256'
Write-Host '  8. Auditoria do historico completo (modo History) e relatorio'
Write-Host '  Nota: git log -- experimental/rc575 mostra so o commit de juncao; o historico original ve-se com git log (sem caminho).'
if (-not $Execute) { Write-Host ''; Write-Host 'Modo plano: nada foi alterado.'; exit 0 }
if (-not $ConfirmStaged) { Fail 'Reveja o resumo acima (ficheiros nao-codigo e maiores) e repita com -ConfirmStaged se estiver correto.' }
if (-not $OtherSessionsPaused) { Fail 'Para executar confirme com -OtherSessionsPaused que as outras sessoes pararam de escrever em C:\AuroraAPI (ver docs\COORDINATION.md).' }
if ($busy.Count -gt 0) { Fail 'Ha processos a usar rc575; terminar/pausar antes.' }

Write-Host ''; Write-Host '== Execucao =='
& powershell -NoProfile -ExecutionPolicy Bypass -File $Aurora update -Yes -BackupOnly
if ($LASTEXITCODE -ne 0) { Fail 'Backup verificado falhou; nada foi alterado.' }

Invoke-GitC init -b main
$hook = Join-Path $Root '.git\hooks\pre-push'
$hookText = "#!/bin/sh`necho 'push BLOQUEADO: publicacao so com autorizacao expressa do utilizador (docs/COORDINATION.md).' >&2`nexit 1`n"
[System.IO.File]::WriteAllText($hook, $hookText, (New-Object System.Text.UTF8Encoding($false)))
Invoke-GitC config core.autocrlf false
Invoke-GitC config core.longpaths true

# 3: o nome antigo deixa de existir; se algo falhar daqui em diante, reverter com: Rename-Item rc575.pre-subtree rc575
Rename-Item -Path $Old -NewName 'rc575.pre-subtree'
try {
    Invoke-GitC add -A
    & powershell -NoProfile -ExecutionPolicy Bypass -File $Audit -Mode Staged -Root $Root
    if ($LASTEXITCODE -eq 2) { Invoke-GitC reset -q; throw 'Achados HIGH em stage: abortado antes do commit.' }
    Invoke-GitC commit -q -m "Baseline: Aurora oficial (nucleo v90, Unified, motores, ops) - snapshot de 2026-12-02"

    Invoke-GitC subtree add --prefix=experimental/rc575 $PreFwd $Branch -m "Import experimental/rc575 (historico original preservado)"

    & git.exe -C $Root merge-base --is-ancestor $tip HEAD
    if ($LASTEXITCODE -ne 0) { throw 'O tip original do rc575 NAO e antepassado de HEAD.' }
    $imported = [int](& git.exe -C $Root rev-list --count $tip)
    if ($imported -ne $count) { throw ("Commits importados " + $imported + " != originais " + $count) }
    Write-Host ("  historico preservado: " + $imported + " commits, tip " + $tip.Substring(0, 12))

    $null = & robocopy $Pre $Old /E /R:1 /W:1 /NFL /NDL /NJH /NJS /NP /XD '.git'
    if ($LASTEXITCODE -ge 8) { throw 'robocopy ao repor ficheiros falhou.' }
    $bad = 0
    foreach ($f in Get-ChildItem $Pre -Recurse -File -Force | Where-Object { $_.FullName -notmatch '\\\.git\\' }) {
        $rel = $f.FullName.Substring($Pre.Length).TrimStart('\')
        $t = Join-Path $Old $rel
        if (-not (Test-Path $t) -or (Get-FileHash $f.FullName).Hash -ne (Get-FileHash $t).Hash) { $bad++ }
    }
    if ($bad -gt 0) { throw ("Paridade FALHOU em " + $bad + " ficheiro(s).") }
    Write-Host '  paridade SHA256 com o rc575 original: OK (trabalho nao submetido reposto como alteracoes pendentes)'
} catch {
    Write-Host ("FALHA: " + $_.Exception.Message) -ForegroundColor Red
    Write-Host 'O rc575 original continua intacto em experimental\rc575.pre-subtree. Para reverter: remover a pasta experimental\rc575 (se criada) e Rename-Item experimental\rc575.pre-subtree rc575; o .git novo pode ser apagado.' -ForegroundColor Yellow
    exit 1
}

& powershell -NoProfile -ExecutionPolicy Bypass -File $Audit -Mode History -Root $Root
$h = $LASTEXITCODE
Write-Host ''
Write-Host ("Concluido. Auditoria do historico: " + $(if ($h -eq 0) { 'limpa' } elseif ($h -eq 1) { 'MED a rever' } else { 'HIGH - NAO PUBLICAR' }))
Write-Host 'Sem remotos; push bloqueado pelo hook. Registe a conclusao em docs\COORDINATION.md.'
exit $h
