# Auditoria integral do código

Os identificadores remetem para [`FINDINGS.md`](FINDINGS.md). Os ficheiros desta auditoria ficam em `docs/audit/`, pelo que a contagem `git ls-files` (494) inclui os ficheiros da auditoria. A base centralizada tem 433 (`git ls-tree -r ac6ce63`), e as contagens da tabela são as da base.

## Inventário por componente

| Componente | Ficheiros | Linhas (py/cs/js/ps1) | Estado de validação |
|---|---|---|---|
| `server/` (Core: FastAPI, Guardian, cálculo, routers v8x) | 18 | 2529 | Smoke EXEC; Guardian só COD |
| `aurora_unified/` (Gateway, orquestrador, worker, keystore, ficheiros) | 64 | 4847 | Testes EXEC (SSE, revogação, autenticação administrativa); sondas EXEC + SIM |
| `supervisor/` (gestão de serviços, segredos, túnel) | 13 | 2293 | 50/52 EXEC com stubs |
| `gateway/` (legado) | 11 | 591 | Duplicado; não executado em produção |
| `engines/` (.NET IFC/DWG) | 13 | 1063 | Compilação e execução EXEC |
| `experimental/rc575` (laboratório) | 271 | 13919 | 100/101 EXEC; leitura por agente (AGT) |
| `dashboard/` | 4 | HTML de 835 KB | Só COD (0 `innerHTML`); não testado num browser |
| `ops/` (11), `config/` (8), `models/` (2), `docs/` (7) | 28 | 695 (ops) | Smoke EXEC; manifesto de integridade 89/89 OK |

## Cobertura de leitura

| Nível | Ficheiros |
|---|---|
| **Integral** | `server/compute.py`, `server/main.py`, `server/lab_v6.py`, `server/v888_guardian.py`, `aurora_unified/{app,orchestrator,worker,keystore,files,lane,core_client,config,tasks}.py`, `supervisor/{manager,secrets_store}.py`, `engines/ifc/Program.cs`, `engines/dwg/Program.cs`, os 29 módulos `rc*` (pelo agente) |
| **Parcial** (excertos e grep) | `server/admin_api.py`, `server/v8*.py`, `supervisor/service.py`, `aurora_unified/translate.py`, `gateway/*`, `dashboard/index.html` |
| **Grep apenas** | Restantes `experimental/rc575/*`, scripts de `ops/` |
| **Não lido** | Documentação histórica em `docs/` (exceto ECOSSISTEMA e CENTRALIZACAO), fixtures binárias |

## Constatações por componente

### Gateway (`aurora_unified/app.py`)

- **Bom.** Autenticação por chave com hash SHA-256 e tombstones (S03); âmbitos por rota; quotas diárias e mensais; `max_conc` por chave; allowlist estrita para o Core (S06); erros padronizados.
- **Grave.** O contador de falhas é global (F01). As restrições de modelo só se aplicam a `MODEL_PATHS` (F03). O cálculo partilha a lane `heavy` (F04). O `Content-Disposition` não é sanitizado (F19). O "SSE" é bufferizado (F20).
- **Estrutural.** O tenant é um sufixo da chave (F21). Os limites e as tarefas vivem em memória (F12).

### Core (`server/main.py`)

- **Bom.** O Guardian tem uma fila justa com aging e lease, e valida o envelope JSON. O cálculo usa Decimal.
- **Problemas.**
  - `Semaphore(1)` e `MAX_ACTIVE=1` (F05).
  - A porta do Ollama está fixa (F06).
  - Estão montados 13 routers de laboratório com chamadas à Internet (F16).
  - `/v1/embeddings` lê o corpo sem limite próprio. O Guardian limita-o a 16 MiB.
  - Usa `on_event`, que está obsoleto.
  - Coexistem duas fontes de chave: `AURORA_API_KEY` e o keystore do Gateway.

### Orquestrador (`aurora_unified/orchestrator.py`)

- **Bom.** A intenção é classificada por regex, o que é previsível. O LLM só produz JSON de parâmetros. A ancoragem e a abstenção existem.
- **Grave.** A ancoragem só verifica a presença do número (F02). Não reconhece o formato português (F08). O chat e a visão devolvem números sem verificação (F07). O modelo `aurora-pro` está fixo (F03).

### Worker (`aurora_unified/worker.py`)

- **Bom.** O token é comparado com hmac. Os trabalhos pesados correm num subprocesso com kill da árvore (S08). O limite de pedido é 12 MB. Os motores nunca são promovidos (S07).
- **Problemas.** Um `LOCK` global permite um trabalho de cada vez. `frac()` não tem limite e `science.eval` corre fora do isolamento (F18). `op_status` só reconhece `.exe` (F15).

### Supervisor

- **Bom.** Não sonda o Gateway para não alimentar F01. Usa Credential Manager no Windows. O túnel é verificado por 401 e pela ausência de admin exposto.
- **Problema.** Em Linux não tem backend de segredos (F11).

### Motores .NET

- **Bom.** Limite de 32 MB, SHA-256 antes e depois, unidades normalizadas, declaração explícita de "não medição", licenças MIT.
- **Limite.** Fazem inventário, não medição. A normalização usa `double`. As fixtures são pequenas (F10).

### Laboratório (`experimental/rc575`)

- **Bom.** 100/101 testes. A sandbox WASI tem hash verificado.
- **Problemas.**
  - Há duplicação extensa (F17): 3 sistemas de memória, 4 tokenizadores, `rc_identity` paralelo, 3 servidores HTTP.
  - `exec_module` corre sem verificação de hash (`aurora_rc572d1_semantic.py:7`).
  - Os documentos contradizem-se (F26).
  - 9 módulos do laboratório são carregados pelo worker de produção (via `rc_pdf`, `rc_ocr`, `rc_vision`, …). A fronteira entre laboratório e produção não está bem traçada.

### Legado (`gateway/`)

Proxy Ollama com `keystore.py` próprio. Duplica `aurora_unified`. Recomenda-se arquivá-lo depois de confirmar que nada depende dele (F17).

## Qualidade transversal

| Aspeto | Avaliação | Evidência |
|---|---|---|
| Segurança de código (bandit) | Sem `shell=True` nem SQL por concatenação; B108 (`/tmp`) em `secrets_store` | `evidence/bandit_production.txt` |
| Testes | Bons onde existem; sem runner único, sem CI e sem cobertura medida | F13 |
| Portabilidade | O Core, o Gateway e o worker correm em Linux; o laboratório, o worker e o Supervisor têm partes só para Windows | F14, F15, F11 |
| Duplicação | Elevada no laboratório e no legado | F17 |
| Concorrência | Correta mas serializada (`Semaphore(1)`, `LOCK`, `MAX_ACTIVE=1`) | F05 |
| Observabilidade | Logs em ficheiro e ledger JSONL; sem métricas Prometheus/OTel | COD |

## Mapa das 25 áreas pedidas

| # | Área | Onde | Classe dominante |
|---|---|---|---|
| 1 | Arquitetura | 02, 03 | COD |
| 2 | Código | este documento | COD + EXEC |
| 3 | Gateway atual | este documento; F01, F03, F04 | EXEC + SIM |
| 4 | Gateway legado | este documento; F17 | COD (não executado) |
| 5 | Guardian | este documento; F05, F20 | COD |
| 6 | Supervisor | este documento; F06, F11 | EXEC com stubs |
| 7 | Orquestrador | este documento; F02, F07, F08 | EXEC + SIM |
| 8 | Workers | este documento; F15, F18 | EXEC + COD |
| 9 | Motores Python/.NET | 06; F09, F10 | EXEC |
| 10 | API | 02, 03; S12, F21 | EXEC + COD |
| 11 | Dashboard | este documento | COD (não testado num browser) |
| 12 | IA | 07; F22 | N/V |
| 13 | Modelos | 07; F25 | COD + N/V |
| 14 | Memória/RAG | F17, F24 | COD + AGT |
| 15 | Motores determinísticos | 06 | EXEC |
| 16 | Segurança | 04 | EXEC + COD |
| 17 | Desempenho | 05 | EXEC + SIM; inferência N/V |
| 18 | Concorrência | 05 §1.2–1.3; F04, F05 | EXEC + SIM |
| 19 | Escalabilidade | 10 | Modelo paramétrico (estimativa) |
| 20 | Portabilidade Windows/Linux | F11, F13, F14, F15; S01 | EXEC (Linux); Windows N/V |
| 21 | Dependências e licenças | S10, F25 | EXEC |
| 22 | Testes | F13; CHECKPOINT | EXEC |
| 23 | Integrações empresariais | **Não auditado.** O repositório não tem código de integração com ERP, CRM ou contabilidade além da API compatível com OpenAI e Anthropic; o monorepo empresarial e o ConstruPilot não estão no âmbito | N/V |
| 24 | Infraestrutura futura e custos operacionais | 08, 09, 10 | Estimativa com fontes datadas |
| 25 | Preparação comercial | 14, 12 (P1, P4-4) | Síntese |
