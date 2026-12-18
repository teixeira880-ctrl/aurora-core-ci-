# Fase II — Engineering Hardening: estado de implementação

Ramo: `engineering/project-absolute-phase2`.
- O ramo `audit/project-absolute` é preservado (`3a42fe7`) e o `main` não foi alterado (`ac6ce63`); verificado com `git ls-remote` a 2026-12-04.
- Não há merges sem aprovação explícita.

| Etapa | Âmbito | Estado |
|---|---|---|
| **A** | F01, F02, F03 | **Aprovada condicionalmente; condições de fecho cumpridas** ([QUALITY_GATE_A.md](QUALITY_GATE_A.md) §9). Sem autorização de produção, deploy ou merge |
| B | Concorrência e desempenho (F04, F05, F18) | **Concluída, aguarda aprovação do Gate B** ([QUALITY_GATE_B.md](QUALITY_GATE_B.md)). A Etapa C não é iniciada sem essa aprovação |
| C | Multiempresa | Não iniciada |
| D | Persistência | Não iniciada |
| E | Segurança e Linux (F16…) | Não iniciada |
| F | Motores ConstruPilot | Não iniciada |
| G | Inteligência real | Não iniciada |

## Documentos

| Ficheiro | Conteúdo |
|---|---|
| [QUALITY_GATE_A.md](QUALITY_GATE_A.md) | Alterações, ficheiros, evidência antes e depois, testes, benchmarks, compatibilidade, riscos e recomendação do Advisor |
| [FINDINGS_STATUS.md](FINDINGS_STATUS.md) | Constatações corrigidas e pendentes, riscos residuais e critérios de produção |
| [DECISIONS.md](DECISIONS.md) | Decisões técnicas, variáveis de ambiente, limites e justificações, alterações de arquitetura |
| [ADVISOR.md](ADVISOR.md) | Registo das consultas ao Advisor |
| [QUALITY_GATE_B.md](QUALITY_GATE_B.md) | Gate B: metas T1–T10, critérios §12, regressão, riscos e revisão do Advisor |
| [CONCURRENCY_ARCHITECTURE.md](CONCURRENCY_ARCHITECTURE.md) | Causas do F04, classes de admissão, gestão de recursos, limites conhecidos |
| [WORKLOAD_ISOLATION.md](WORKLOAD_ISOLATION.md) | Mapa das cargas e regras de colocação para motores novos |
| [BENCHMARK_RESULTS.md](BENCHMARK_RESULTS.md) | Antes e depois com 1–100 clientes (modelo SIMULADO) |
| [BENCHMARK_TARGETS.md](BENCHMARK_TARGETS.md) | Metas fixadas antes da medição |
| [COMPUTE_EXPANSION_PLAN.md](COMPUTE_EXPANSION_PLAN.md) | Contrato multi-GPU e passos seguintes |
| [CLOUDFLARE_CLIENT_IP.md](CLOUDFLARE_CLIENT_IP.md) | Fronteira de confiança do IP de origem |
| [KEY_MIGRATION.md](KEY_MIGRATION.md) | Migração de permissões (só de leitura) |
| `evidence/before`, `evidence/baseline` | Estado em `dad5b7e` |
| `evidence/after` | Estado depois da Etapa A |
| `evidence/stage_b/` | Etapa B: `before/`, `after_final/`, `f18/`, `regression_final/` |
| `tools/run_baseline.sh`, `tools/gate_a_probe.py`, `tools/bench_concurrency.py`, `tools/integration_stack.py` | Reprodução |

## Reproduzir

```bash
pip install -r requirements.txt
python3 -B -m unittest discover -s aurora_unified/tests -p 'test_p2_*.py'      # testes de regressão (71 no Gate A; 96 no Gate B)
python3 -B docs/audit/project-absolute/tools/audit_probe.py                     # sondas A–C (sem modelo)
python3 -B docs/audit/project-absolute/tools/stub_model_probe.py                # sondas E–G (modelo SIMULADO, porta 11434 livre)
python3 -B docs/engineering/phase2/tools/gate_a_probe.py                        # gate completo (modelo SIMULADO)
FAKE_OLLAMA=<stub.py> docs/engineering/phase2/tools/run_baseline.sh <python> <dir_saida>
```

Benchmark da Etapa B (modelo SIMULADO, portas 11434 e 8000–8002 livres): ver o cabeçalho de `tools/bench_concurrency.py`.

O `run_baseline.sh` precisa do symlink `/home/claude/core`, usado pelo `admin_auth_test`, e da porta 11434 livre.
