# Aurora — estado atual (2026-12-08)

Ramo de trabalho: `claude/aurora-universal`, criado a partir de `integration/aurora-unified-1.0` (a1f65db).
Este documento só regista o que foi **executado e observado**. O que não foi executado está marcado como tal.

## Linhas do repositório (lidas em 2026-12-08)

| Linha | HEAD | Notas |
|---|---|---|
| `main` | ac6ce63 | Core 0.9.0-rc0.1 (`VERSION`). Protegido. |
| `integration/aurora-unified-1.0` | a1f65db | Linha de integração do proprietário. Base do PR #3 em 7c2ed9e + `docs/integration/CONSTRUCTION_LEARNING.md`. |
| PR #3 `review/auditoria-construction-2026-12-04` | 4b4b53b | Colaborador. 28 commits à frente de a1f65db, só no `orchestrator.py` entre os ficheiros partilhados do servidor. Em uso num PC. **Não alterado.** |
| PR #1 `claude/gate-b-closure` | 0e206ea | Gate B. Bloqueado à espera de revisão. |
| PR #2 `claude/construction-360` | 9c367ba | Rascunho. Construction 360 (motores, leitores DXF/IFC, avaliação de modelos). |
| `claude/zealous-hawking-hiq6uw` | c828445 | Leitor IFC `plans.ifc.spaces`, protocolo v2. |

O gate 1 do proprietário ("revisão independente e integração dos três PRs, sem sobrescrita") **continua aberto**. Este ramo empilha-se sobre ele.

## Linha de base executada na linha de integração (a1f65db)

Python 3.12.3, contentor Linux, sem Ollama nem GPU.

| Suíte | Comando | Resultado | Evidência |
|---|---|---|---|
| `aurora_unified/tests/test_*.py` | `python -B -m unittest discover -s tests -p 'test_*.py'` | 12 testes OK (um só ficheiro, `test_buffered_sse.py`, núcleo simulado) | `evidence/baseline/base_unified.log` |
| `ops/test_aps_md.py` | `python -B ops/test_aps_md.py` | 8 OK | `evidence/baseline/test_aps_md.log` |
| `ops/test_btp_mode.py` | idem | 6 OK | idem |
| `ops/test_construction_engines.py` | idem | 91 OK | idem |
| `ops/test_file_readers.py` | idem | 14 OK | idem |
| `ops/test_image_fallback.py` | idem | 3 OK | idem |
| `ops/test_stair_engine_cp.py` | `pytest` (venv só de desenvolvimento) | 15 OK. Com `python ops/…` não corre nada: o ficheiro é estilo pytest | — |
| `ops/smoke_clone.py` | `python -B ops/smoke_clone.py` | OK. Core, Gateway, worker e Supervisor sobem; `model_inference: false` | `evidence/baseline/smoke.log` |
| `revocation_test.py` | `python -B tests/revocation_test.py` | PASS | `evidence/baseline/revocation_test.log` |
| `admin_auth`, `admin_keys`, `supervisor_health`, `supervisor`, `control_center` | idem | **Não executáveis num clone**: caminhos fixos `/home/claude/core` e `/home/claude/aua` | `evidence/baseline/*.log` |
| `channels_test.py` | idem | FALHA "stable tag existe" (exige um repositório preparado por `make_live_repo.sh`) | `evidence/baseline/channels_test.log` |
| `parity`, `phase2`, `admin_keys` (base `a1f65db` vs. este ramo) | 3.12 | Pilha descartável do PR #1, Ollama SIMULADO, ligações temporárias em `/home/claude`. Iguais nos dois: parity 31/31, phase2 48/49 (falha igual na base: upload >12 MB → 413; causa não investigada; stub v1, e o PR #1 obteve 49/49 com o stub v2), admin_keys 94/94. Sem atraso no stub, o teste de concorrência do phase2 falhou uma vez neste ramo e passou na base (uma execução de cada). Causa provável: corrida de tempos. Com `STUB_DELAY=1` passou nos dois | `evidence/regression/` |
| `dashboard_ui`, `nav_perf`, `versions_ui`, `admin_persist`, `auth_ui`, `supervisor_ui` | — | **Não executados** | — |

## O que este ramo acrescentou (verificado)

Ver `AURORA_DEVELOPMENT_LOG.md` e `AURORA_CAPABILITY_MATRIX.md`.
