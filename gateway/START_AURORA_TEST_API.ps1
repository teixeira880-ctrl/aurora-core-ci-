# Starts the ConstruPilot test gateway on 127.0.0.1:8001 (does not touch Aurora on port 8000).
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Py = Join-Path (Split-Path -Parent $Root) '.venv\Scripts\python.exe'
$Data = Join-Path $Root 'data'
$Logs = Join-Path $Root 'logs'
$PidFile = Join-Path $Data 'gateway.pid'
$Port = 8001

if (-not (Test-Path $Py)) { throw "Python not found: $Py" }
New-Item -ItemType Directory -Force -Path $Data, $Logs | Out-Null
# restrict data folder (key hashes) to the current user
& icacls $Data /inheritance:r /grant:r "$($env:USERNAME):(OI)(CI)F" | Out-Null

# Ollama must be up and have both Aurora models
try { $tags = Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 5 }
catch { throw 'Ollama is not reachable on 127.0.0.1:11434. Start it first.' }
$names = @($tags.models | ForEach-Object { $_.name })
foreach ($m in @('granite3.3:2b', 'qwen3:4b-instruct-2507-q4_K_M')) {
    if ($names -notcontains $m) { throw "Model missing in Ollama: $m" }
}

if (-not (Test-Path (Join-Path $Data 'keys.json'))) {
    Write-Warning 'No API key yet. Create one with: .\MANAGE_AURORA_TEST_KEY.ps1 create'
}

# already running?
if (Test-Path $PidFile) {
    $old = [int](Get-Content $PidFile -ErrorAction SilentlyContinue)
    $proc = Get-CimInstance Win32_Process -Filter "ProcessId=$old" -ErrorAction SilentlyContinue
    if ($proc -and $proc.CommandLine -like '*run_gateway.py*') { Write-Host "Already running (PID $old)."; exit 0 }
    Remove-Item $PidFile -Force
}
if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) {
    throw "Port $Port is already in use by another process. Not starting."
}

$p = Start-Process -FilePath $Py -ArgumentList 'run_gateway.py' -WorkingDirectory $Root -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $Logs 'gateway.out') -RedirectStandardError (Join-Path $Logs 'gateway.err')
Set-Content -Path $PidFile -Value $p.Id

$ok = $false
for ($i = 0; $i -lt 30; $i++) {
    Start-Sleep -Milliseconds 500
    if ($p.HasExited) { throw "Gateway exited. See $Logs\gateway.err" }
    $l = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
    if ($l.Count -gt 0) { $ok = $true; break }
}
if (-not $ok) { Stop-Process -Id $p.Id -Force; Remove-Item $PidFile -Force; throw 'Gateway did not start listening.' }
$bad = @($l | Where-Object { $_.LocalAddress -ne '127.0.0.1' })
if ($bad.Count -gt 0) { Stop-Process -Id $p.Id -Force; Remove-Item $PidFile -Force; throw 'Gateway is not bound to 127.0.0.1 only. Stopped.' }
Write-Host "Aurora test API running on http://127.0.0.1:$Port (PID $($p.Id)), loopback only."
