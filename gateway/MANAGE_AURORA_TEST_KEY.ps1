# Usage: .\MANAGE_AURORA_TEST_KEY.ps1 create | rotate [-GraceMinutes N] | revoke -Id <id> | revoke -All | list
# The key is printed ONCE in this console. Only its SHA-256 hash is stored. Changes apply immediately.
param(
    [Parameter(Mandatory = $true, Position = 0)][ValidateSet('create', 'rotate', 'revoke', 'list')][string]$Action,
    [string]$Id,
    [switch]$All,
    [int]$GraceMinutes = 0
)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Py = Join-Path (Split-Path -Parent $Root) '.venv\Scripts\python.exe'
New-Item -ItemType Directory -Force -Path (Join-Path $Root 'data') | Out-Null
Push-Location $Root
try {
    switch ($Action) {
        'create' { & $Py keytool.py create }
        'rotate' { & $Py keytool.py rotate --grace-minutes $GraceMinutes }
        'revoke' { if ($All) { & $Py keytool.py revoke --all } elseif ($Id) { & $Py keytool.py revoke --id $Id } else { throw 'Use -Id <id> or -All' } }
        'list'   { & $Py keytool.py list }
    }
} finally { Pop-Location }
