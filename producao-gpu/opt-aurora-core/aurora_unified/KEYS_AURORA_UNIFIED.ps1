# Uso: .\KEYS_AURORA_UNIFIED.ps1 create [scopes] [rate=N] [max_conc=N] [max_steps=N] [rate_steps=N] [label=X]
#      .\KEYS_AURORA_UNIFIED.ps1 update <id> [scopes=a,b] [rate=N] | list | revoke <id|all> | rotate [minutos_graça]
# Scopes: chat,calc,embeddings,orchestrate (por defeito) + files,documents,vision,plans,memory (só se concedidos)
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$py = Join-Path (Split-Path $here -Parent) '.venv\Scripts\python.exe'
& $py -B (Join-Path $here 'control.py') keys @args
