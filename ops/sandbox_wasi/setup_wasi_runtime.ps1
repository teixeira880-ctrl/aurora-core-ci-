# Windows equivalent of setup_wasi_runtime.sh. NOT executed by the executor (no Windows host attached). Changes nothing outside
# ops\sandbox_wasi\.runtime; enabling the sandbox (AUA_CODE_SANDBOX) is a separate owner decision.
param([Parameter(Mandatory=$true)][string]$Python, [string]$LocalWasm = "")
$ErrorActionPreference = "Stop"
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path; $Rt = Join-Path $Here ".runtime"
$Sha = "e5dc5a398b07b54ea8fdb503bf68fb583d533f10ec3f930963e02b9505f7a763"
$Url = "https://github.com/vmware-labs/webassembly-language-runtimes/releases/download/python%2F3.12.0%2B20231211-040d5a6/python-3.12.0.wasm"
New-Item -ItemType Directory -Force -Path $Rt | Out-Null
& $Python -m pip install --quiet --target $Rt wasmtime==51.0.0; if ($LASTEXITCODE) { throw "pip failed" }
$Dst = Join-Path $Rt "python.wasm"
if ($LocalWasm) { Copy-Item $LocalWasm $Dst -Force } else { Invoke-WebRequest -Uri $Url -OutFile $Dst -UseBasicParsing }
$Got = (Get-FileHash -Algorithm SHA256 $Dst).Hash.ToLower()
if ($Got -ne $Sha) { Remove-Item $Dst; throw "python.wasm hash mismatch: $Got" }
Write-Host "runtime ready: $Rt (sandbox still OFF until AUA_CODE_SANDBOX is set)"
