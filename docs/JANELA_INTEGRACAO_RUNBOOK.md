# Runbook da janela de integração (2026-12-02) — executar no Acer, por esta ordem

Regras: só `127.0.0.1`; sem Cloudflare Tunnel; só o lançador oficial `C:\AuroraAPI\AURORA.ps1`. **Parar e avisar se qualquer verificação falhar.** Abrir PowerShell normal (não administrador) em `C:\AuroraAPI`.

## 0. Pré-condições (só leitura)
```powershell
cd C:\AuroraAPI
Get-Process cloudflared -ErrorAction SilentlyContinue                # esperado: nada
(Invoke-WebRequest http://127.0.0.1:11434/api/tags -UseBasicParsing).Content | Select-String 'qwen3-vl','bge-m3'   # Ollama ativo e modelos presentes
Get-NetTCPConnection -State Listen -LocalPort 8000,8001,8002,11434 -ErrorAction SilentlyContinue | Select LocalAddress,LocalPort,OwningProcess
```
Esperado: Ollama e núcleo (8000) ativos; o 8001 pode ser o gateway antigo; **8002 vazio**; nada fora de 127.0.0.1. Fechar as outras sessões/editores que escrevam em `C:\AuroraAPI`.

## 1. Preflight (só leitura) — critério: código de saída 0
```powershell
.\ops\PREFLIGHT.ps1 -QuietMinutes 5; "exit=$LASTEXITCODE"
```
`3` = ainda há escrita recente (esperar e repetir). `1` = erro de sintaxe/JSON (parar e enviar `reports\official\preflight_*.json`).

## 2. Estado antes (só leitura)
```powershell
.\AURORA.ps1 status
```
Esperado: núcleo `DESATUALIZADO` (a servir código anterior). Anotar PIDs.

## 3. Backup verificável (inclui dados indispensáveis: chaves, ledger, estado)
```powershell
.\AURORA.ps1 update -Yes -BackupOnly
Get-ChildItem .\backups\official | Sort LastWriteTime | Select -Last 1
```
Esperado: mensagem de verificação OK e uma nova pasta `backups\official\<data>-...`.

## 4. Git oficial (preserva histórico do rc575; sem remoto; hook pre-push bloqueia)
```powershell
.\ops\INIT_GIT_OFFICIAL.ps1                       # só plano; ler o resumo do que entra (ficheiros não-código, tamanhos)
# se o resumo estiver limpo (sem chaves/dados/documentos de clientes):
.\ops\INIT_GIT_OFFICIAL.ps1 -Execute -ConfirmStaged -OtherSessionsPaused
git -C C:\AuroraAPI log --oneline -5 ; git -C C:\AuroraAPI remote -v           # remote: vazio
```
Nota: o passo renomeia `experimental\rc575` por instantes; o worker (8002) tem de estar parado (confirmado em 0).

## 5. Reinício coordenado (primeira vez com -AdoptCore)
```powershell
.\AURORA.ps1 restart -Yes -AdoptCore              # pede AURORA_API_KEY (não é gravada)
.\AURORA.ps1 status
```
Verificações:
```powershell
Get-NetTCPConnection -State Listen -LocalPort 8000,8001,8002,11434 | Select LocalAddress,LocalPort,OwningProcess   # 127.0.0.1 em todos
(Invoke-WebRequest http://127.0.0.1:8000/health -UseBasicParsing).Content        # version = 0.9.0-rc0.1, started_at novo
Get-CimInstance Win32_Process | ? { $_.CommandLine -match 'server\.main|run_gateway|worker\.py' } | Select ProcessId,CreationDate,CommandLine
Get-Process cloudflared -ErrorAction SilentlyContinue                              # nada
```
Esperado: PIDs novos (diferentes dos anotados em 2), nenhum `DESATUALIZADO`, gateway = `aurora_unified\run_gateway.py`, worker = `aurora_unified\worker.py`, Ollama intocado.

## 6. Testes reais (Ollama real, qwen3-vl, bge-m3, IFC/DWG) e ledger
```powershell
.\AURORA.ps1 test; "exit=$LASTEXITCODE"
```
Gera `aurora_unified\reports\test_report.{md,json}`, `reports\official\test_*.json` e atualiza `aurora_unified\data\validation_ledger.json` **só com testes que passaram**.

## 7. Benchmark (recolha A/B/C)
```powershell
.\aurora_unified\AURORA.ps1 bench --repeat 3
```
Resultados em `aurora_unified\bench\results\`. **Limite honesto:** a suite incluída tem 7 casos determinísticos e só corre contra a Unified (braço único); a bateria A/B/C integral e a pontuação de qualidade pertencem à sessão de QC independente.

Quando terminar: dizer "feito" (ou colar a primeira linha de erro) e a sessão lê os relatórios.
