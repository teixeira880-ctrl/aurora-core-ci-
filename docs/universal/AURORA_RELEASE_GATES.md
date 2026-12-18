# Portões de qualidade

Nenhum portão está aprovado. O estado reflete a evidência atual, não um parecer.

| Portão | Estado | Bloqueio principal |
|---|---|---|
| Intelligence | PARTIAL | Modelos de 2B e 4B em CPU; sem conjunto de avaliação geral; sem router |
| Image, Cinema, Voice, Music | MISSING | Sem motores, sem modelos licenciados instalados, sem GPU |
| Code | MISSING | rc575 por auditar; sem execução isolada |
| Research | BLOCKED | `search.web` desativado por segurança (decisão a manter) |
| Documents | PARTIAL | Leitura e análise sim (outros ramos); geração de DOCX, XLSX e PPTX não |
| Agent | MISSING | — |
| Security | PARTIAL | Isolamento por chave verificado nas conversas; sem contas, MFA nem testes ofensivos |
| Privacy | PARTIAL | Eliminação real (`secure_delete`); sem exportação de conta nem política de retenção |
| Tenant Isolation | VERIFIED_SIMULATED (conversas) | Falta testar os tenants delegados |
| Design, Accessibility | EXPERIMENTAL | Cliente novo com rótulos e foco visível; sem auditoria de acessibilidade |
| Cost, Performance | PARTIAL | Primeiras medições em CPU (`AURORA_BENCHMARKS.json`); sem GPU |
| Deployment, Recovery | BLOCKED | Não autorizado; o Acer não foi alterado |
| Licensing | PARTIAL | Pesos usados nos testes: Apache-2.0 (`AURORA_MODEL_REGISTRY.json`); catálogo completo no PR #1 |
