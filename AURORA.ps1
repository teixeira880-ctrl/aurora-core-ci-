# AURORA.ps1 - unico comando oficial da Aurora. Apenas 127.0.0.1. Nunca inicia Cloudflare Tunnel.
# Ficheiro ASCII (compativel com Windows PowerShell 5.1).
#
#   .\AURORA.ps1 status                 estado, versao, commit, processos, processos DESATUALIZADOS (so leitura)
#   .\AURORA.ps1 start                  inicia o que falta (nucleo 8000 + Unified 8001); nao mexe em Ollama
#   .\AURORA.ps1 stop -Yes              para so processos Aurora (-AdoptCore inclui os iniciados fora deste script)
#   .\AURORA.ps1 restart -Yes           stop + confirma portas livres + start + status
#   .\AURORA.ps1 update -Yes            backup verificado -> restart -> status -> test   (-BackupOnly, -SkipTest, -Pull)
#   .\AURORA.ps1 test                   identidade da versao + testes reais da Unified (control.py test)
#   .\AURORA.ps1 rollback -Yes          repoe o ultimo backup verificado (-Backup <pasta>, -IncludeData)
#
# Operacoes que reiniciam servicos ou alteram ficheiros exigem -Yes: so depois de coordenar com as outras
# sessoes (docs\COORDINATION.md). Segredos: a chave do nucleo e pedida (ou lida de AURORA_API_KEY) e nunca e gravada.

[CmdletBinding()]
param(
    [Parameter(Position = 0, Mandatory = $true)]
    [ValidateSet('start', 'stop', 'restart', 'status', 'update', 'test', 'rollback')]
    [string]$Action,
    [switch]$Yes,
    [switch]$Json,
    [switch]$AdoptCore,
    [switch]$BackupOnly,
    [switch]$SkipTest,
    [switch]$Pull,
    [string]$Backup,
    [switch]$IncludeData
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Ops = Join-Path $Root 'ops'
$StateDir = Join-Path $Ops 'state'
$LogDir = Join-Path $Ops 'logs'
$RepDir = Join-Path $Root 'reports\official'
$BackDir = Join-Path $Root 'backups\official'
$StateFile = Join-Path $StateDir 'official.json'
foreach ($d in @($StateDir, $LogDir, $RepDir, $BackDir)) { if (-not (Test-Path $d)) { New-Item -ItemType Directory -Force -Path $d | Out-Null } }

$Cfg = Get-Content (Join-Path $Ops 'aurora.config.json') -Raw | ConvertFrom-Json
$Comp = (Get-Content (Join-Path $Ops 'components.json') -Raw | ConvertFrom-Json).components
$P = $Cfg.ports
$ControlPy = Join-Path $Root $Cfg.control_python
$ControlScript = Join-Path $Root $Cfg.unified_control
$Stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
$KeySetHere = $false
# Pastas VOLATEIS/SENSIVEIS: nunca entram em files\ do backup (nem sao repostas pelo rollback). Chaves, estado, ledger e o
# catalogo SQLite do rc575 vao para o balde separado data\ (so se repoem com -IncludeData).
$VolatileDirs = @(
    (Join-Path $Root 'aurora_unified\data'), (Join-Path $Root 'aurora_unified\logs'),
    (Join-Path $Root 'gateway\data'), (Join-Path $Root 'gateway\logs'),
    (Join-Path $Root 'experimental\rc575\.runtime'), (Join-Path $Root 'ops\state'), (Join-Path $Root 'ops\logs'))
$NameXD = @('.venv', '.venv-vision', '__pycache__', 'node_modules', '.git')
$EvidenceDirs = @((Join-Path $Root 'aurora_unified\reports'), (Join-Path $Root 'gateway\results'))   # fazem parte do backup mas o rollback nao os sobrepoe
$DataBucket = @('aurora_unified\data', 'gateway\data', 'experimental\rc575\.runtime', 'experimental\rc575\.git')

function Say([string]$m) { if (-not $Json) { Write-Host $m } }
function Need-Yes([string]$what) {
    if (-not $Yes) { throw "A operacao '$what' reinicia servicos ou altera ficheiros. Coordene com as outras sessoes (docs\COORDINATION.md) e repita com -Yes." }
}
function Read-State { if (Test-Path $StateFile) { try { return Get-Content $StateFile -Raw | ConvertFrom-Json } catch { } } return [pscustomobject]@{} }
function Save-State($o) { $o | ConvertTo-Json -Depth 6 | Set-Content -Path $StateFile -Encoding UTF8 }

function Get-Listeners([int]$port) {
    $out = @()
    $conns = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue
    foreach ($c in $conns) {
        $w = Get-CimInstance Win32_Process -Filter ("ProcessId=" + $c.OwningProcess) -ErrorAction SilentlyContinue
        $cmd = ''; $created = $null
        if ($w) { $cmd = [string]$w.CommandLine; $created = $w.CreationDate }
        $out += [pscustomobject]@{ Port = $port; Addr = [string]$c.LocalAddress; Pid = [int]$c.OwningProcess; Cmd = $cmd; Created = $created }
    }
    return $out
}
function Get-AuroraProcs {
    $rx = 'server\.main:app|run_gateway\.py|rc58_api\.py|rc_pdf_worker\.py|aurora_unified[\\/]worker\.py|rc_studio\.py'
    $all = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -and ($_.CommandLine -match $rx) -and ($_.ProcessId -ne $PID) }
    return @($all | ForEach-Object { [pscustomobject]@{ Pid = [int]$_.ProcessId; Cmd = [string]$_.CommandLine; Created = $_.CreationDate } })
}
function Test-Loopback($ls) { foreach ($l in $ls) { if ($l.Addr -ne '127.0.0.1' -and $l.Addr -ne '::1') { return $false } } return $true }
function Get-NewestMtime($globs) {
    $newest = [datetime]'2000-01-01'
    foreach ($g in $globs) {
        $items = Get-ChildItem -Path (Join-Path $Root $g) -File -ErrorAction SilentlyContinue
        foreach ($i in $items) { if ($i.LastWriteTime -gt $newest) { $newest = $i.LastWriteTime } }
    }
    return $newest
}
function Get-TreeHash($globs) {
    $lines = @()
    foreach ($g in $globs) {
        $items = Get-ChildItem -Path (Join-Path $Root $g) -File -ErrorAction SilentlyContinue | Sort-Object FullName
        foreach ($i in $items) { $lines += ($i.Name + ':' + (Get-FileHash -Algorithm SHA256 -Path $i.FullName).Hash) }
    }
    if ($lines.Count -eq 0) { return $null }
    $sha = [System.Security.Cryptography.SHA256]::Create()
    $bytes = [System.Text.Encoding]::UTF8.GetBytes(($lines -join "`n"))
    return (($sha.ComputeHash($bytes) | ForEach-Object { $_.ToString('x2') }) -join '').Substring(0, 16)
}
function Get-GitInfo {
    $r = [ordered]@{ repo = $false; commit = $null; branch = $null; dirty_files = $null; remotes = @() }
    if (-not (Test-Path (Join-Path $Root '.git'))) { return $r }
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) { return $r }
    $r.repo = $true
    $r.commit = (& git --no-optional-locks -C $Root rev-parse --short=12 HEAD 2>$null)
    $r.branch = (& git --no-optional-locks -C $Root rev-parse --abbrev-ref HEAD 2>$null)
    $r.dirty_files = @(& git --no-optional-locks -C $Root status --porcelain 2>$null).Count
    $r.remotes = @(& git --no-optional-locks -C $Root remote 2>$null)
    return $r
}
function Get-CoreHealth {
    try { $h = Invoke-RestMethod -Uri ("http://127.0.0.1:" + $P.core + "/health") -TimeoutSec 5; return $h } catch { return $null }
}

function Get-Identity {
    $ver = (Get-Content (Join-Path $Root 'VERSION') -TotalCount 1).Trim()
    $git = Get-GitInfo
    $problems = @(); $warnings = @()
    $comps = @()
    foreach ($c in $Comp) {
        $probeOut = @()
        foreach ($pr in @($c.probes)) {
            $f = Join-Path $Root $pr.file; $val = $null
            if (Test-Path $f) {
                $m = [regex]::Match((Get-Content $f -Raw), $pr.regex)
                if ($m.Success) { if ($m.Groups.Count -gt 1) { $val = $m.Groups[1].Value } else { $val = $m.Value } }
            }
            $probeOut += [pscustomobject]@{ label = $pr.label; found = $val }
        }
        $newest = Get-NewestMtime @($c.paths)
        $proc = $null
        if ($c.process) {
            $ls = @(Get-Listeners ([int]$c.process.port) | Where-Object { $_.Cmd -match $c.process.match })
            if ($ls.Count -gt 0) {
                $l = $ls[0]
                $stale = $false
                if ($l.Created) { $stale = ($l.Created -lt $newest.AddSeconds(-2)) }
                $proc = [pscustomobject]@{ pid = $l.Pid; created = $(if ($l.Created) { $l.Created.ToString('s') } else { $null }); loopback = (Test-Loopback $ls); code_newest_file = $newest.ToString('s'); stale = $stale }
                if ($stale) { $problems += ("DESATUALIZADO: " + $c.id + " (pid " + $l.Pid + ") arrancou antes da ultima alteracao do codigo em disco - reiniciar em janela coordenada.") }
                if (-not (Test-Loopback $ls)) { $problems += ("NAO LOOPBACK: " + $c.id) }
            }
        }
        $comps += [pscustomobject]@{ id = $c.id; role = $c.role; owner = $c.owner; declared = $c.declared; status = $c.status; integration = $c.integration; probes = $probeOut; tree_hash = (Get-TreeHash @($c.paths)); process = $proc }
    }
    $health = Get-CoreHealth
    if ($health -and $health.version -and ($health.version -ne $ver)) { $warnings += ("VERSAO: o /health do nucleo diz '" + $health.version + "' e VERSION diz '" + $ver + "' (pedido registado a sessao-nucleo em docs\COORDINATION.md).") }
    $cf = @(Get-Process -Name cloudflared -ErrorAction SilentlyContinue)
    if ($cf.Count -gt 0) { $problems += 'cloudflared esta a correr (nao deve nesta fase).' }
    $lst = @{}
    foreach ($k in @('core', 'gateway', 'worker', 'ollama')) { $lst[$k] = @(Get-Listeners ([int]$P.$k) | ForEach-Object { [pscustomobject]@{ pid = $_.Pid; addr = $_.Addr; created = $(if ($_.Created) { $_.Created.ToString('s') } else { $null }) } }) }
    foreach ($k in @('core', 'gateway', 'worker')) { foreach ($x in $lst[$k]) { if ($x.addr -ne '127.0.0.1' -and $x.addr -ne '::1') { $problems += ("Porta " + $P.$k + " nao esta em loopback (" + $x.addr + ").") } } }
    foreach ($x in @(Get-Listeners ([int]$P.gateway))) { if ($x.Cmd -match 'run_gateway\.py' -and $x.Cmd -notmatch 'aurora_unified') { $problems += ("Porta " + $P.gateway + " servida por um gateway que NAO e a Unified (pid " + $x.Pid + "; gateway antigo?).") } }
    $orph = @(Get-AuroraProcs)
    return [ordered]@{
        ts = (Get-Date).ToString('s'); official_version = $ver; git = $git
        core_health = $health; cloudflared_running = ($cf.Count -gt 0)
        listeners = $lst; components = $comps; aurora_processes = $orph
        warnings = $warnings; problems = $problems
    }
}

function Show-Status {
    $id = Get-Identity
    $file = Join-Path $RepDir ("identity_" + $Stamp + ".json")
    $id | ConvertTo-Json -Depth 8 | Set-Content -Path $file -Encoding UTF8
    if ($Json) { Write-Host ($id | ConvertTo-Json -Depth 8) } else {
        Write-Host ""
        Write-Host ("AURORA oficial  versao " + $id.official_version + "   commit " + $(if ($id.git.repo) { $id.git.commit + " (" + $id.git.branch + ", " + $id.git.dirty_files + " ficheiros alterados)" } else { 'SEM GIT (ver ops\INIT_GIT_OFFICIAL.ps1)' }))
        foreach ($k in @('core', 'gateway', 'worker', 'ollama')) { $x = $id.listeners[$k]; Write-Host ("  porta " + $P.$k + " (" + $k + "): " + $(if ($x.Count -gt 0) { 'ATIVA pid ' + $x[0].pid + ' ' + $x[0].addr + ' desde ' + $x[0].created } else { 'parada' })) }
        if ($id.core_health) { Write-Host ("  /health nucleo: versao " + $id.core_health.version + " estado " + $id.core_health.status) }
        Write-Host "  componentes:"
        foreach ($c in $id.components) {
            $pr = ($c.probes | ForEach-Object { $_.label + '=' + $_.found }) -join '; '
            Write-Host ("   - " + $c.id + " declarado " + $c.declared + " | " + $pr + " | hash " + $c.tree_hash + $(if ($c.process) { ' | processo pid ' + $c.process.pid + $(if ($c.process.stale) { ' DESATUALIZADO' } else { ' atualizado' }) } else { '' }) + $(if ($c.integration) { ' | ' + $c.integration } else { '' }))
        }
        foreach ($w in $id.warnings) { Write-Host ("  AVISO: " + $w) -ForegroundColor Yellow }
        foreach ($p in $id.problems) { Write-Host ("  PROBLEMA: " + $p) -ForegroundColor Red }
        Write-Host ("  identidade guardada em " + $file)
    }
    return $id
}

function Ensure-CoreKey {
    if ($env:AURORA_API_KEY) { return }
    $s = Read-Host 'AURORA_API_KEY do nucleo (nao e gravada)' -AsSecureString
    $b = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($s)
    try { $env:AURORA_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($b) } finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b) }
    $script:KeySetHere = $true
}

function Stop-ByPid($procId, $created) {
    try {
        $p = Get-Process -Id $procId -ErrorAction Stop
        if ($created -and ([math]::Abs(($p.StartTime - [datetime]$created).TotalSeconds) -gt 3)) { Say ("PID " + $procId + " foi reutilizado por outro processo; nao terminado."); return }
        Stop-Process -Id $procId -Force
    } catch { }
}
function Wait-PortFree([int]$port, [int]$sec) {
    for ($i = 0; $i -lt $sec; $i++) { if (@(Get-Listeners $port).Count -eq 0) { return $true }; Start-Sleep -Seconds 1 }
    return (@(Get-Listeners $port).Count -eq 0)
}

function Test-GatewayRegistered($l) {
    $f = Join-Path $Root 'aurora_unified\data\state.json'
    if (-not (Test-Path $f)) { return $false }
    try { $g = (Get-Content $f -Raw | ConvertFrom-Json).gateway } catch { return $false }
    if (-not $g) { return $false }
    if ([int]$g.pid -eq $l.Pid) { return $true }
    $w = Get-CimInstance Win32_Process -Filter ("ProcessId=" + $l.Pid) -ErrorAction SilentlyContinue
    return [bool]($w -and ([int]$w.ParentProcessId -eq [int]$g.pid))   # o launcher do venv e o pai do processo que escuta
}
# Listeners nas portas geridas que este script NAO iniciou/registou (core fora do script, gateway antigo, processos alheios)
function Get-UnmanagedBlockers {
    $st = Read-State; $out = @()
    foreach ($k in @('core', 'gateway', 'worker')) {
        foreach ($l in @(Get-Listeners ([int]$P.$k))) {
            $managed = $false
            if ($k -eq 'core' -and ($st.PSObject.Properties.Name -contains 'core') -and $st.core -and ([int]$st.core.pid -eq $l.Pid)) { $managed = $true }
            if ($k -eq 'gateway' -and ($l.Cmd -match 'aurora_unified') -and (Test-GatewayRegistered $l)) { $managed = $true }
            if ($k -eq 'worker' -and ($l.Cmd -match 'aurora_unified[\\/]worker\.py')) { $managed = $true }   # worker RC5.9 da Unified: ciclo de vida do control.py da Unified
            if (-not $managed) { $out += [pscustomobject]@{ Port = [int]$P.$k; Pid = $l.Pid; Aurora = [bool]($l.Cmd -match 'server\.main:app|run_gateway\.py|rc58_api\.py|rc_pdf_worker\.py|aurora_unified[\\/]worker\.py'); Cmd = $l.Cmd } }
        }
    }
    return $out
}

function Do-Stop {
    Need-Yes 'stop'
    # PRE-VERIFICACAO: se algo nao registado ocupa uma porta gerida, aborta SEM parar nada (evita deixar o Acer a meio)
    $blk = @(Get-UnmanagedBlockers)
    $foreign = @($blk | Where-Object { -not $_.Aurora })
    $adopt = @($blk | Where-Object { $_.Aurora })
    if ($foreign.Count -gt 0) { throw ("Porta(s) ocupada(s) por processo(s) que nao sao da Aurora: " + (($foreign | ForEach-Object { [string]$_.Port + '/pid ' + $_.Pid }) -join ', ') + ". Nada foi parado e nao os toco.") }
    if ($adopt.Count -gt 0 -and -not $AdoptCore) { throw ("Processo(s) Aurora nao registados neste script: " + (($adopt | ForEach-Object { [string]$_.Port + '/pid ' + $_.Pid }) -join ', ') + ". Nada foi parado. Se sao o nucleo/gateway antigos que quer substituir, repita com -AdoptCore.") }
    $st = Read-State
    # gateway Unified registado: delega no control.py (para apenas o PID que ele registou)
    if (Test-Path $ControlScript) { & $ControlPy -B $ControlScript stop | Out-Null }
    # nucleo registado por este script
    if ($st.PSObject.Properties.Name -contains 'core' -and $st.core) { Stop-ByPid $st.core.pid $st.core.created }
    # processos Aurora nao registados, ja autorizados com -AdoptCore (nunca o Ollama)
    foreach ($a in $adopt) { Say ("A parar processo Aurora nao registado: porta " + $a.Port + ", pid " + $a.Pid); Stop-ByPid $a.Pid $null }
    $st2 = Read-State; if ($st2.PSObject.Properties.Name -contains 'core') { $st2.PSObject.Properties.Remove('core') }; Save-State $st2
    foreach ($k in @('core', 'gateway', 'worker')) { if (-not (Wait-PortFree ([int]$P.$k) 15)) { Say ("AVISO: porta " + $P.$k + " continua ocupada.") } }
    $left = @(Get-AuroraProcs)
    if ($left.Count -gt 0) { Say ("AVISO: processos Aurora ainda ativos: " + (($left | ForEach-Object { $_.Pid }) -join ', ')) } else { Say 'Sem processos Aurora ativos.' }
}

function Do-Start {
    if (@(Get-Process -Name cloudflared -ErrorAction SilentlyContinue).Count -gt 0) { throw 'cloudflared esta a correr; nao arranco nesta fase.' }
    if (@(Get-Listeners ([int]$P.ollama)).Count -eq 0) { throw 'Ollama nao esta a escutar em 11434. Inicie-o primeiro (nao e gerido por este script).' }
    Ensure-CoreKey
    $st = Read-State
    $coreL = @(Get-Listeners ([int]$P.core))
    if ($coreL.Count -eq 0) {
        $py = $Cfg.core_python
        if (-not (Test-Path $py)) { throw ("Interpretador do nucleo nao encontrado: " + $py + " (ops\aurora.config.json)") }
        $argList = @('-m', 'uvicorn', $Cfg.core_module, '--host', $Cfg.host, '--port', [string]$P.core)
        $proc = Start-Process -FilePath $py -ArgumentList $argList -WorkingDirectory $Root -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $LogDir 'core.out') -RedirectStandardError (Join-Path $LogDir 'core.err')
        $ok = $false
        for ($i = 0; $i -lt [int]$Cfg.health_timeout_seconds; $i++) { Start-Sleep -Seconds 1; if (Get-CoreHealth) { $ok = $true; break } }
        $ls = @(Get-Listeners ([int]$P.core))
        if (-not $ok -or $ls.Count -eq 0 -or -not (Test-Loopback $ls)) { Stop-ByPid $proc.Id $null; throw ('O nucleo nao arrancou em loopback com /health OK. Ver ' + (Join-Path $LogDir 'core.err')) }
        $created = (Get-Process -Id $proc.Id).StartTime.ToString('s')
        $st | Add-Member -NotePropertyName core -NotePropertyValue ([pscustomobject]@{ pid = $proc.Id; created = $created; started_by = 'AURORA.ps1'; python = $py }) -Force
        Save-State $st
        Say ("Nucleo iniciado (pid " + $proc.Id + ").")
    } else {
        if ($coreL[0].Cmd -notmatch 'server\.main:app') { throw ("A porta " + $P.core + " esta ocupada por um processo que nao e o nucleo Aurora (pid " + $coreL[0].Pid + ").") }
        Say ("Nucleo ja ativo (pid " + $coreL[0].Pid + "); nao reiniciado. Se estiver DESATUALIZADO use: .\AURORA.ps1 restart -Yes -AdoptCore")
    }
    # Unified: delega no control.py. So conta como "ativo" se o processo for MESMO a Unified (o gateway antigo tambem escuta na 8001).
    $gw = @(Get-Listeners ([int]$P.gateway))
    if ($gw.Count -eq 0) { & $ControlPy -B $ControlScript start; if ($LASTEXITCODE -ne 0) { throw 'control.py start falhou (ver mensagem acima).' } }
    elseif ($gw[0].Cmd -match 'aurora_unified') { Say ("Unified ja ativa (pid " + $gw[0].Pid + ").") }
    else { throw ("A porta " + $P.gateway + " esta ocupada por um gateway que NAO e a Unified (pid " + $gw[0].Pid + "; provavel gateway antigo). Pare-o com: .\AURORA.ps1 stop -Yes -AdoptCore") }
    Say 'Worker RC5.9 (porta 8002): iniciado/registado pelo control.py da Unified; ver o estado com: .\AURORA.ps1 status'
}

function New-VerifiedBackup([string]$reason) {
    $dest = Join-Path $BackDir ($Stamp + '-' + $reason)
    $files = Join-Path $dest 'files'
    New-Item -ItemType Directory -Force -Path $files | Out-Null
    & icacls $dest /inheritance:r /grant:r ($env:USERNAME + ':(OI)(CI)F') | Out-Null
    $items = @('server', 'aurora_unified', 'gateway', 'dashboard', 'tools', 'config', 'models', 'security', 'deployment', 'ops', 'docs', 'experimental\rc575')
    $xd = @($NameXD + $VolatileDirs)
    foreach ($it in $items) {
        $src = Join-Path $Root $it
        if (Test-Path $src) {
            $null = & robocopy $src (Join-Path $files $it) /E /R:1 /W:1 /NFL /NDL /NJH /NJS /NP /XD $xd /XF '*.pyc'
            if ($LASTEXITCODE -ge 8) { throw ("robocopy falhou em " + $it + " (codigo " + $LASTEXITCODE + ")") }
        }
    }
    foreach ($f in @('VERSION', 'AURORA.ps1', '.gitignore')) { if (Test-Path (Join-Path $Root $f)) { Copy-Item (Join-Path $Root $f) $files -Force } }
    # verificacao: hash de cada ficheiro copiado contra a origem (a origem pode estar a ser escrita por outra sessao)
    $lines = New-Object System.Collections.ArrayList; $bad = @(); $n = 0; $bytes = 0
    foreach ($f in Get-ChildItem -Path $files -Recurse -File) {
        $rel = $f.FullName.Substring($files.Length).TrimStart('\')
        $h = (Get-FileHash -Algorithm SHA256 -Path $f.FullName).Hash
        $srcf = Join-Path $Root $rel
        if (Test-Path $srcf) { $hs = (Get-FileHash -Algorithm SHA256 -Path $srcf -ErrorAction SilentlyContinue).Hash; if ($hs -and $hs -ne $h) { $bad += $rel } }
        [void]$lines.Add($h + '  ' + $rel); $n++; $bytes += $f.Length
    }
    $lines | Set-Content -Path (Join-Path $dest 'SHA256.txt') -Encoding ASCII
    # dados sensiveis (chaves, estado, ledger) copiados em separado e nunca para o Git
    $dataDest = Join-Path $dest 'data'
    foreach ($dd in $DataBucket) { $s = Join-Path $Root $dd; if (Test-Path $s) { $null = & robocopy $s (Join-Path $dataDest $dd) /E /R:1 /W:1 /NFL /NDL /NJH /NJS /NP; if ($LASTEXITCODE -ge 8) { throw ("robocopy dados falhou: " + $dd) } } }
    $git = Get-GitInfo
    $meta = [ordered]@{ ts = (Get-Date).ToString('s'); reason = $reason; version = (Get-Content (Join-Path $Root 'VERSION') -TotalCount 1).Trim(); git_commit = $git.commit; files = $n; bytes = $bytes; changed_during_backup = $bad; verified = ($bad.Count -eq 0) }
    $meta | ConvertTo-Json -Depth 4 | Set-Content -Path (Join-Path $dest 'meta.json') -Encoding UTF8
    if ($bad.Count -gt 0) { throw ("Backup INCONSISTENTE: " + $bad.Count + " ficheiro(s) mudaram durante a copia (outra sessao a escrever?). Ex.: " + ($bad | Select-Object -First 3) -join ', ') }
    Say ("Backup verificado: " + $dest + " (" + $n + " ficheiros)")
    return $dest
}
function Test-BackupIntegrity([string]$dir) {
    $files = Join-Path $dir 'files'; $sum = Join-Path $dir 'SHA256.txt'
    if (-not (Test-Path $sum)) { return $false }
    foreach ($ln in Get-Content $sum) {
        $h = $ln.Substring(0, 64); $rel = $ln.Substring(66); $f = Join-Path $files $rel
        if (-not (Test-Path $f)) { return $false }
        if ((Get-FileHash -Algorithm SHA256 -Path $f).Hash -ne $h) { return $false }
    }
    return $true
}

function Do-Test {
    $id = Show-Status
    $idFile = Join-Path $RepDir ("identity_" + $Stamp + ".json")
    if (@(Get-Listeners ([int]$P.gateway)).Count -eq 0 -or @(Get-Listeners ([int]$P.core)).Count -eq 0) { throw 'Nucleo e/ou Unified nao estao ativos. Use: .\AURORA.ps1 start' }
    Ensure-CoreKey
    $before = Get-Date
    & $ControlPy -B $ControlScript test
    $code = $LASTEXITCODE
    $tr = Join-Path (Split-Path $ControlScript -Parent) 'reports\test_report.json'
    $out = Join-Path $RepDir ("test_" + $Stamp + ".json")
    if (Test-Path $tr) {
        $rep = Get-Content $tr -Raw | ConvertFrom-Json
        $fresh = ((Get-Item $tr).LastWriteTime -ge $before)
        $wrap = [ordered]@{ identity = $id; identity_file = $idFile; control_exit_code = $code; report_is_fresh = $fresh; unified_report = $rep }
        $wrap | ConvertTo-Json -Depth 10 | Set-Content -Path $out -Encoding UTF8
        Say ("Relatorio de teste + identidade da versao: " + $out)
    }
    if ($code -ne 0) { Say 'Testes com FALHAS (ver acima).' }
    return $code
}

function Do-Rollback {
    Need-Yes 'rollback'
    $src = $Backup
    if (-not $src) {
        $cands = Get-ChildItem $BackDir -Directory -ErrorAction SilentlyContinue | Sort-Object Name -Descending
        foreach ($c in $cands) { $m = Join-Path $c.FullName 'meta.json'; if (Test-Path $m) { if ((Get-Content $m -Raw | ConvertFrom-Json).verified) { $src = $c.FullName; break } } }
    }
    if (-not $src -or -not (Test-Path $src)) { throw 'Nenhum backup verificado encontrado em backups\official.' }
    Say ("A verificar integridade de " + $src)
    if (-not (Test-BackupIntegrity $src)) { throw 'Backup FALHOU a verificacao SHA256. Rollback abortado; nada foi alterado.' }
    $null = New-VerifiedBackup 'pre-rollback'
    Do-Stop
    $files = Join-Path $src 'files'
    $rxd = @($NameXD + $VolatileDirs + $EvidenceDirs)   # nunca sobrepor chaves, estado, logs, evidencias nem .git
    foreach ($d in Get-ChildItem $files -Directory) {
        $null = & robocopy $d.FullName (Join-Path $Root $d.Name) /E /R:1 /W:1 /NFL /NDL /NJH /NJS /NP /XD $rxd
        if ($LASTEXITCODE -ge 8) { throw ("robocopy falhou ao repor " + $d.Name) }
    }
    foreach ($f in Get-ChildItem $files -File) { Copy-Item $f.FullName (Join-Path $Root $f.Name) -Force }
    if ($IncludeData) {
        foreach ($dd in $DataBucket) {
            if ($dd -like '*.git') { continue }   # o .git aninhado nunca e reposto (a raiz pode ja ter repositorio proprio)
            $s = Join-Path $src ('data\' + $dd); if (Test-Path $s) { $null = & robocopy $s (Join-Path $Root $dd) /E /R:1 /W:1 /NFL /NDL /NJH /NJS /NP }
        }
    }
    else { Say 'Chaves, ledger, estado e logs atuais NAO foram tocados (use -IncludeData para repor chaves/estado do backup).' }
    Say 'Rollback concluido (ficheiros novos nao sao apagados). A reiniciar.'
    Do-Start
    $null = Show-Status
}

try {
    switch ($Action) {
        'status' { $id = Show-Status; if ($id.problems.Count -gt 0) { exit 1 } }
        'start' { Do-Start; $null = Show-Status }
        'stop' { Do-Stop }
        'restart' {
            Need-Yes 'restart'; Do-Stop
            foreach ($k in @('core', 'gateway', 'worker')) { if (@(Get-Listeners ([int]$P.$k)).Count -gt 0) { throw ("Porta " + $P.$k + " ainda ocupada: nao arranco para nao haver dois servidores.") } }
            Do-Start
            $id = Show-Status; if ($id.problems.Count -gt 0) { exit 1 }
        }
        'update' {
            Need-Yes 'update'
            $null = New-VerifiedBackup 'pre-update'
            if ($BackupOnly) { Say 'Apenas backup (-BackupOnly).'; break }
            if ($Pull) {
                $g = Get-GitInfo
                if (-not $g.repo) { throw 'Sem repositorio Git (ops\INIT_GIT_OFFICIAL.ps1).' }
                if ($g.remotes.Count -eq 0) { Say 'Sem remoto configurado: nada para puxar. Nunca faco push.' }
                else { & git -C $Root pull --ff-only; if ($LASTEXITCODE -ne 0) { throw 'git pull --ff-only falhou; nada reiniciado.' } }
            }
            Do-Stop
            foreach ($k in @('core', 'gateway', 'worker')) { if (@(Get-Listeners ([int]$P.$k)).Count -gt 0) { throw ("Porta " + $P.$k + " ainda ocupada.") } }
            Do-Start
            $id = Show-Status
            if ($id.problems.Count -gt 0) { throw 'Estado final com PROBLEMAS (ver acima).' }
            if (-not $SkipTest) { $c = Do-Test; if ($c -ne 0) { exit 1 } }
        }
        'test' { $c = Do-Test; if ($c -ne 0) { exit 1 } }
        'rollback' { Do-Rollback }
    }
} finally {
    if ($KeySetHere) { Remove-Item Env:\AURORA_API_KEY -ErrorAction SilentlyContinue }
}
