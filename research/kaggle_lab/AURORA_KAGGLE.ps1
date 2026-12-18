param(
    [Parameter(Mandatory=$true)]
    [ValidateSet('Setup','Test','Quota','Prepare','Push','Status','Fetch')][string]$Action,
    [string]$KaggleUser,
    [double]$GpuHours = -1,
    [double]$TpuHours = -1,
    [string]$RunName = 'smoke-001'
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if ($RunName -notmatch '^[A-Za-z0-9_-]{1,64}$') { throw 'Invalid RunName' }
$LabRoot = $PSScriptRoot
$Runtime = Join-Path $LabRoot '.runtime'
$Python = Join-Path $LabRoot '.venv\Scripts\python.exe'
$KaggleCli = Join-Path $LabRoot '.venv\Scripts\kaggle.exe'
function Invoke-Checked([string]$Program, [string[]]$Arguments) {
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Program failed with code $LASTEXITCODE" }
}
Push-Location $LabRoot
try {
    if ($Action -eq 'Setup') {
        if (-not (Test-Path $Python)) { Invoke-Checked 'py' @('-3.12','-m','venv',(Join-Path $LabRoot '.venv')) }
        Invoke-Checked $Python @('-m','pip','install','kaggle==2.2.5')
        Write-Output 'CLI installed. Authenticate with Kaggle locally; never paste tokens into chat or Git.'
        return
    }
    if (-not (Test-Path $Python)) { throw 'Run -Action Setup first' }
    New-Item -ItemType Directory -Force -Path $Runtime | Out-Null
    $Quota = Join-Path $Runtime 'quota.json'
    $Upload = Join-Path $Runtime ('upload-' + $RunName)
    $Download = Join-Path $Runtime ('download-' + $RunName)
    $StageRoot = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'AuroraLab\candidates'
    $Stage = Join-Path $StageRoot $RunName
    $env:PATH = (Split-Path $KaggleCli) + [IO.Path]::PathSeparator + $env:PATH
    switch ($Action) {
        'Test' { Invoke-Checked $Python @('-B','-m','unittest','discover','-s','tests','-v') }
        'Quota' {
            if ($GpuHours -lt 0 -or $TpuHours -lt 0) { throw 'Enter remaining hours displayed in Kaggle; do not use estimates' }
            Invoke-Checked $Python @('lab.py','quota',$Quota,'--gpu',$GpuHours.ToString([Globalization.CultureInfo]::InvariantCulture),'--tpu',$TpuHours.ToString([Globalization.CultureInfo]::InvariantCulture))
        }
        'Prepare' { Invoke-Checked $Python @('client.py','prepare','--owner',$KaggleUser,'--quota',$Quota,'--directory',$Upload) }
        'Push' { Invoke-Checked $Python @('client.py','push','--owner',$KaggleUser,'--quota',$Quota,'--directory',$Upload) }
        'Status' { Invoke-Checked $Python @('client.py','status','--owner',$KaggleUser,'--directory',$Runtime) }
        'Fetch' { Invoke-Checked $Python @('client.py','fetch','--owner',$KaggleUser,'--directory',$Download,'--stage',$Stage) }
    }
} finally { Pop-Location }
