# Capability Registry — arquitetura

Estado: **desenho**. Estende o registo que já existe; não cria outro.

## 1. Estado atual

`aurora_unified/registry.py` já implementa o essencial:

- Os estados são **calculados, não declarados** (docstring, linhas 1-4):
  - `AVAILABLE` exige uma sonda ok e uma entrada de execução real no `validation_ledger.json` para a versão atual;
  - `EXPERIMENTAL`, `DEGRADED` e `UNAVAILABLE` cobrem os restantes casos.
- `record()` (linha 24) só é chamado pelo executor de testes reais no Acer.
- `SPEC` (linhas 31-61) tem uma linha por capacidade com os campos id, grupo, implementado, sonda, limites, razão, estado máximo e nota.

O que falta para o pedido Omega:

- contrato de entrada e saída;
- permissões (scopes);
- validador;
- custo;
- risco;
- métricas;
- testes associados;
- ligação aos modelos e motores do catálogo.

## 2. Proposta: colunas adicionais em `SPEC`

| Coluna nova | Conteúdo | Exemplo (`calculations.concrete_volume`) |
|---|---|---|
| `contract` | esquema JSON de entrada e saída (ficheiro em `aurora_unified/contracts/`) | `concrete_volume.v1.json` |
| `scopes` | scopes exigidos (já existem em `aua_defs.SCOPES`) | `["calc"]` (`aua_defs.py:8`) |
| `engines` | `catalog_id` dos modelos e motores usados | (id a criar no catálogo para o motor Decimal do Core) |
| `validator` | função que verifica a saída antes de a devolver | `grounded()` de `orchestrator.py:29` |
| `deterministic` | se o resultado é calculado por um motor determinístico | `true` |
| `limits` | já existe | — |
| `cost_unit` | unidade de custo medida (ms de GPU, ms de CPU) | `cpu_ms` |
| `risk` | baixo, médio ou alto, mais a razão | `low: aritmética exata` |
| `metrics` | nomes das métricas emitidas | `latency_ms`, `abstentions` |
| `tests` | ids dos testes que a validam (ligados ao ledger) | `test_p2_…` |

**Regras:**

- Uma capacidade cujo `engines` inclua uma tecnologia sem licença `APPROVED` ou `CONDITIONAL` com documento fica em `UNAVAILABLE`, com a razão `licence`.
- O estado continua a ser calculado. Nenhuma coluna nova permite declarar `AVAILABLE`.

## 3. Invariantes (testes futuros)

1. Cada linha de `SPEC` tem `contract`, `scopes`, `engines` e `tests`. As capacidades com `implemented=False` têm `engines` vazio.
2. Cada `catalog_id` em `engines` existe em `catalog/technologies.json`.
3. Um `catalog_id` com estado `BLOCKED`, `RESEARCH_ONLY` ou `LEGAL_REVIEW_REQUIRED` força a capacidade para `UNAVAILABLE`.
4. `AVAILABLE` continua a exigir uma entrada no ledger com `real_engine=true` para a versão atual.

## 4. Não validado

- O custo por capacidade não foi medido em nenhuma.
- Os esquemas de contrato não existem; os pedidos são validados no código de cada rota.

## 5. Decisões do proprietário

- Escala de risco: aceitar três níveis ou usar a escala do `AURORA_RISK_REGISTER.md` existente em `experimental/rc575`.
