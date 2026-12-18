# Revisão independente (FABLE) — PENDENTE

Nesta sessão, o executor tem acesso a uma ferramenta "Advisor". Essa ferramenta:
- foi consultada **antes** da integração, sobre a estratégia de merges e as verificações a fazer;
- foi consultada de novo no fim da ronda;
- tem identidade não confirmada.

Seguindo a regra da missão ("Não simular uma revisão independente caso o FABLE não esteja efetivamente disponível"), essas consultas ficam registadas como **orientação do Advisor**, e não como revisão independente nem como aprovação de gate.

| Gate | Objeto | Estado |
|---|---|---|
| GEN-1 | estratégia de integração (produção como primeiro pai, merges `--no-ff`, união nos conflitos) | orientação recebida antes da execução; **revisão independente PENDENTE** |
| GEN-2 | resolução dos conflitos em `app.py`, `orchestrator.py` e `authz.py` (merge `16d9a1d`) | **PENDENTE** |
| GEN-3 | quota diária sem TOCTOU (`66fee1a`) | **PENDENTE** |
| GEN-4 | pesquisa web desligada por defeito no Genesis (`36bfe47`) | **PENDENTE**; é também decisão do proprietário |
| GEN-5 | alterações anteriores da linha de inteligência (agent.py, worker.py, conversations.py, code_exec.py, contas, streaming) | **PENDENTE** (já estavam REVIEW_PENDING) |
| GEN-6 | `af89250`: extras voltam a lançar 403; `extras.claims` em `/v1/tasks` | **PENDENTE**. O Advisor encontrou os dois defeitos numa consulta de orientação; essa consulta não conta como revisão independente. |
