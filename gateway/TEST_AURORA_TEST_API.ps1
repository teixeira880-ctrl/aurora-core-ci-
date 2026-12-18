# Runs the real-machine security/integration tests against the RUNNING gateway (start it first).
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Py = Join-Path (Split-Path -Parent $Root) '.venv\Scripts\python.exe'
Push-Location $Root
try { & $Py real_tests.py } finally { Pop-Location }
Write-Host "Results (no secrets): $Root\results\real_test_results.md"
