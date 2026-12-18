# Arquitetura futura recomendada

**Objetivo.** A Aurora passa a ser o motor central de ConstruPilot, INFINITY, TITAN, Finance, Marketing, RH, Law, Órbita e Aurora OS, sem duplicar motores. Esta arquitetura é uma **proposta**: nada aqui está implementado.

## Princípio: evoluir sem reconstruir

| Preservar | Evoluir | Substituir |
|---|---|---|
| Guard/keystore (hash, tombstones, âmbitos), autenticação administrativa, worker isolado, motores .NET, padrão "LLM interpreta, motor calcula", Guardian como política de justiça | Orquestrador (parse com unidades), Gateway (multiempresa), cálculo (catálogo de motores) | Estado em JSON e memória → Postgres + Redis; `Semaphore(1)` → servidor de inferência com batching; contador de falhas global |

## Camadas alvo

```
Produtos (ConstruPilot, Finance, Law, …) ── SDK / API /v1 versionada (OpenAPI + JSON Schema por motor)
        │
API Gateway (stateless, N réplicas)
  identidade: Organização → Produto → Projeto → Chave/Utilizador
  quotas e faturação por organização × produto × motor · limites em Redis · auditoria imutável
        │
  ┌─────┴───────────────┬──────────────────────────┬─────────────────────────┐
  ▼                     ▼                          ▼                         ▼
Lane determinística   Lane de inferência          Lane de documentos        Lane assíncrona
(motores puros,       (router de modelos:         (PDF/OCR/IFC/DWG em       (fila Redis/Postgres:
 sem fila partilhada   local vLLM/Ollama ↔         workers isolados,          tarefas longas,
 com LLM)              API externa por política)   N réplicas)                webhooks)
  │                     │                          │
Catálogo de motores   Verificação de saída:      Extração → modelo de quantidades com
(versão, unidades,    números do LLM → motor     proveniência (entidade IFC/GUID, layer DWG, página)
 proveniência, hash)  ou marcados "não verificado"
        │
Armazenamento: Postgres (organizações, chaves, uso, tarefas, auditoria) · objeto S3-compatível (ficheiros) · pgvector (RAG por organização)
```

## Decisões-chave

1. **Contratos versionados.** `/v1/engines/{engine}@{semver}` com esquema de entrada e de saída. As unidades são explícitas, por exemplo `{"value": "18", "unit": "mm"}`, nunca números nus. A resposta inclui `engine_version`, `input_hash`, `rounding_policy` e `provenance[]`.
2. **Multiempresa.** A organização é a raiz. O isolamento é por `org_id` em todas as tabelas, com row-level security no Postgres. O RAG e os ficheiros ficam particionados por organização. Quotas: organização × produto × motor × período.
3. **Separação de lanes.** O cálculo determinístico nunca espera pela inferência (corrige F04). A inferência usa um servidor com batching contínuo (vLLM ou similar; a escolher após benchmark), em substituição de `Semaphore(1)` (F05).
4. **Router de modelos.** O modelo local fica como omissão, por custo e privacidade. A API externa só é usada por política do produto e da organização (por exemplo, raciocínio difícil, código, contratos), com registo de custos. O Core deixa de ter a porta fixa (F06).
5. **Verificação de saída.** Todo o número apresentado como resultado vem de um motor, ou é marcado `unverified` (F07).
6. **Segredos.** Usar um backend por sistema operativo: Credential Manager no Windows e, em Linux, systemd-creds, um ficheiro root-only fora de `/tmp` ou Vault (F11).
7. **Observabilidade.** OpenTelemetry com métricas por organização e produto; os traces ligam o pedido, o parse, o motor e a proveniência.

## Caminho de migração (sem big-bang)

1. **P0 no código atual:** F01, F02 e F03.
2. Extrair a lane determinística e fazer a porta do Ollama configurável (F04, F06).
3. Introduzir Postgres e Redis por trás das interfaces atuais (`keystore`, `usage`, `tasks`) e manter o formato de chave.
4. Adicionar Organização e Produto acima da chave, migrando cada chave existente para uma organização "default".
5. Introduzir o servidor de inferência com batching ao lado do Ollama e comutar por configuração.
6. Construir o catálogo de motores e o primeiro motor de medição IFC com proveniência (ver [06](06-MOTORES-CALCULO.md)).
