# Reproduce the experimental lab (experimental\rc575) on Windows: Wasmtime 51.0.0 + Python WASI 3.12.0 (pinned SHA-256), then
# run the suite. NOT executed by the executor (no Windows machine available); prepared from the Linux procedure.
# Usage: .\ops\lab\setup_lab_runtime.ps1 -Python C:\path\python.exe [-LocalWasm C:\path\python.wasm]
param([Parameter(Mandatory = $true)][string]$Python, [string]$LocalWasm = '')
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$Rt = Join-Path $Root 'experimental\rc575\.runtime'
$Sha = 'e5dc5a398b07b54ea8fdb503bf68fb583d533f10ec3f930963e02b9505f7a763'
$Url = 'https://github.com/vmware-labs/webassembly-language-runtimes/releases/download/python%2F3.12.0%2B20231211-040d5a6/python-3.12.0.wasm'  # asset name not verified
New-Item -ItemType Directory -Force -Path $Rt | Out-Null
& $Python -m pip install --quiet --target $Rt wasmtime==51.0.0
if ($LASTEXITCODE -ne 0) { throw 'pip install wasmtime falhou' }
$Wasm = Join-Path $Rt 'python.wasm'
if ($LocalWasm) { Copy-Item $LocalWasm $Wasm -Force } else { Invoke-WebRequest -Uri $Url -OutFile $Wasm }
if ((Get-FileHash $Wasm -Algorithm SHA256).Hash.ToLower() -ne $Sha) { Remove-Item $Wasm; throw 'SHA-256 do python.wasm não confere' }
Push-Location (Join-Path $Root 'experimental\rc575'); try { & $Python -B -m unittest discover } finally { Pop-Location }
