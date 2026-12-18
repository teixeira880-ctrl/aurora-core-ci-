# Paridade: nenhuma capacidade anterior foi perdida

## Núcleo (verificação mecânica, original vs atual)
| Ficheiro | Rotas originais | Rotas atuais | Diferença |
|---|---|---|---|
| `server/main.py` | 10 (`@app/@router`) | 11 | **+** `POST /v1/embeddings`; nenhuma removida |
| `server/core_lab.py` | `/ask`, `/notes` (GET/POST/DELETE), `/status` | idênticas | `/ask` já não chama `POST /v1/chat/completions` por HTTP (função em processo) |
| `server/v888_guardian.py` | `GET /v1/guardian/status` | idem | **+** `POST /v1/scheduler/lease`, `DELETE /v1/scheduler/lease/{id}`; campos novos no estado |
| `v81`–`v90` | — | **não tocados** | — |
`GET /v1/system|stats|engines|models` passam a estar isentos da fila (antes davam 503 se ocupado). Originais: `backups\core-fix-20261202` (restauro: `aurora_unified\AURORA.ps1 restore-core`, sem reiniciar nada).
Identificador de versão: `/health` e `FastAPI(version=)` leem agora `C:\AuroraAPI\VERSION` (P1).

## Unified (fase 1 → 3)
Mantidos e testados (parity 31/31): chat completions, responses, messages, models, capabilities, calculations (concrete_volume), tasks, chaves (`keys` create/update/revoke/rotate/list, formato `cpk_…`), rate limit, erros 503/429 sem "quota", auditoria sem segredos. Acrescentados: embeddings, files, documents/images/analyze, aurora/run, aurora/memory, workers, orquestração.
Gateway antigo `C:\AuroraAPI\gateway\` e `backups\pre-consolidation-20261202`: **intocados**. Chaves existentes (`aurora_unified\data\keys.json`): intocadas (campo novo `delegate_tenants` só em chaves novas; ausente = falso).
**Mudança de comportamento (intencional, de segurança):** `X-Aurora-Tenant` só é aceite em chaves criadas/atualizadas com `delegate_tenants=1`; noutras dá 400 (antes era aceite de qualquer chave). A ConstruPilot, se usar o cabeçalho, precisa de `.\aurora_unified\AURORA.ps1 keys update <id> delegate_tenants=1`.
**Estado AVAILABLE:** as 5 entradas do ledger do build 0.1.0 não contam no build 0.3.0 (o caminho de chat do núcleo mudou); `AURORA.ps1 test` regista de novo.
