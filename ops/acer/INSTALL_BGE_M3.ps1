# Install BGE-M3 (ONNX) for Aurora Unified hybrid memory recall on the Acer. Authorised by the owner subject to a resource check.
# NOT executed by the executor (no Windows host attached). The memory flag stays OFF: this script never sets AUA_MEMORY_EMBED_DIR.
#
# What it does, in order, and stops at the first failure:
#  1. resource check, measured WITH the Core already loaded (run it while Aurora is running):
#     free disk on the target drive >= 6 GB (model 2.2 GB + wheels + margin); available physical RAM >= 3 GB (bge-m3 fp32
#     needs about 2.3 GB resident while embedding); otherwise it prints the numbers and exits without changing anything;
#  2. installs onnxruntime 1.32.0 (MIT) and tokenizers 0.23.3 (Apache-2.0) into the EXISTING .venv (no other package is changed);
#  3. downloads the 6 model files from huggingface.co/BAAI/bge-m3 at the pinned revision and checks every SHA-256
#     (a mismatch deletes the file and aborts);
#  4. runs one embedding smoke test and prints the vector size and the seconds it took.
# Rollback: delete the model directory; `pip uninstall onnxruntime tokenizers` only if they were not present before (the
# script records what it installed in install_bge_m3.log).
param([string]$Target = "", [switch]$CheckOnly)
$ErrorActionPreference = "Stop"
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$Root = Split-Path -Parent (Split-Path -Parent $Here)
$Py = Join-Path $Root ".venv\Scripts\python.exe"
if (-not $Target) { $Target = Join-Path $Root "models\bge-m3-onnx" }
$Log = Join-Path $Here "install_bge_m3.log"
function Say($m) { $l = "{0:s} {1}" -f (Get-Date), $m; Write-Host $l; Add-Content -Path $Log -Value $l }
if (-not (Test-Path $Py)) { Say "ERRO: .venv nao encontrado em $Py"; exit 1 }

# 1. resources
$drive = (Get-Item (Split-Path -Qualifier $Root)).PSDrive
$freeGB = [math]::Round((Get-PSDrive $drive.Name).Free / 1GB, 2)
$os = Get-CimInstance Win32_OperatingSystem
$availGB = [math]::Round($os.FreePhysicalMemory * 1KB / 1GB, 2)
$totalGB = [math]::Round($os.TotalVisibleMemorySize * 1KB / 1GB, 2)
$core = Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -match "ollama|python|uvicorn" } |
        Measure-Object WorkingSet64 -Sum
Say ("recursos: disco livre {0} GB; RAM disponivel {1} GB de {2} GB; processos Aurora/Ollama {3} GB" -f $freeGB, $availGB, $totalGB, [math]::Round($core.Sum / 1GB, 2))
$ok = $true
if ($freeGB -lt 6) { Say "INSUFICIENTE: disco livre < 6 GB"; $ok = $false }
if ($availGB -lt 3) { Say "INSUFICIENTE: RAM disponivel < 3 GB com o Core carregado"; $ok = $false }
if (-not $ok) { Say "nada foi alterado"; exit 2 }
if ($CheckOnly) { Say "verificacao de recursos OK (-CheckOnly: nada foi alterado)"; exit 0 }

# 2. dependencies (only these two; versions as validated in the executor's container)
$before = & $Py -m pip freeze
Add-Content -Path $Log -Value ("antes: " + ($before -join "; "))
& $Py -m pip install --quiet "onnxruntime==1.32.0" "tokenizers==0.23.3"
if ($LASTEXITCODE) { Say "ERRO: pip falhou"; exit 3 }

# 3. model files, pinned revision, SHA-256 checked
$Rev = "5617a9f61b028005a4858fdac845db406aefb181"
$Files = [ordered]@{
  "onnx/model.onnx"             = "f84251230831afb359ab26d9fd37d5936d4d9bb5d1d5410e66442f630f24435b"
  "onnx/model.onnx_data"        = "1eebfb28493f67bba03ce0ef64bfdc7fc5a3bd9d7493f818bb1d78cd798416b4"
  "onnx/tokenizer.json"         = "6710678b12670bc442b99edc952c4d996ae309a7020c1fa0096dd245c2faf790"
  "onnx/tokenizer_config.json"  = "7e4c1cc848840aeccdd763458c18dd525eb0f795c992e00ebe9c28554e7db2d4"
  "onnx/special_tokens_map.json"= "8c785abebea9ae3257b61681b4e6fd8365ceafde980c21970d001e834cf10835"
  "onnx/config.json"            = "f24afd5de914fba8c668426c43d208a1a54022500c63b2c160be20891686fce8"
}
foreach ($f in $Files.Keys) {
  $dst = Join-Path $Target ($f -replace "/", "\")
  New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dst) | Out-Null
  if (-not (Test-Path $dst) -or (Get-FileHash -Algorithm SHA256 $dst).Hash.ToLower() -ne $Files[$f]) {
    Invoke-WebRequest -Uri "https://huggingface.co/BAAI/bge-m3/resolve/$Rev/$f" -OutFile $dst -UseBasicParsing
  }
  $h = (Get-FileHash -Algorithm SHA256 $dst).Hash.ToLower()
  if ($h -ne $Files[$f]) { Remove-Item $dst; Say "ERRO: hash de $f nao confere ($h)"; exit 4 }
  Say "ok $f"
}

# 4. smoke test through the product's own embedder (no flag change)
$env:PYTHONPATH = Join-Path $Root "aurora_unified"
$code = "import time,semantic_recall as s; e=s.onnx_embedder(r'$Target'); t=time.time(); v=e(['teste de memoria']); print(len(v[0]), round(time.time()-t,2))"
& $Py -c $code
if ($LASTEXITCODE) { Say "ERRO: teste de embedding falhou"; exit 5 }
Say "BGE-M3 instalado em $Target. A memoria hibrida continua DESLIGADA; ativar = AUA_MEMORY_EMBED_DIR=$Target (decisao do proprietario)."
