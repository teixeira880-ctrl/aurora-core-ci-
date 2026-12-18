# Matriz de diferenças: servidor (fotografia) × Genesis fase II

Origem: `producao-gpu/opt-aurora-core` (fotografia do servidor de 11/12/2026 03:44, sem segredos). Comparada com os ficheiros versionados (`git ls-files`) do ramo `integration/aurora-genesis-phase2`, nas mesmas pastas de topo, com `cmp` ficheiro a ficheiro. **Não é o servidor ao vivo.**

Resumo: **0** ficheiros só no servidor · **137** só no Genesis · **42** diferentes.

Versão anterior desta matriz: indicava 27 diferentes porque excluía `tests/` e `requirements.txt`. O erro foi detetado pela revisão independente (D12).

## Ficheiros diferentes

| Ficheiro | Linhas só Genesis / só servidor |
|---|---|
| `aurora_unified/app.py` | +257 / −51 |
| `aurora_unified/aua_defs.py` | +12 / −2 |
| `aurora_unified/channels.py` | +1 / −1 |
| `aurora_unified/config.py` | +52 / −5 |
| `aurora_unified/core_client.py` | +80 / −6 |
| `aurora_unified/errors.py` | +5 / −2 |
| `aurora_unified/extras.py` | +164 / −62 |
| `aurora_unified/file_readers.py` | +1 / −1 |
| `aurora_unified/keystore.py` | +2 / −0 |
| `aurora_unified/lane.py` | +25 / −10 |
| `aurora_unified/orchestrator.py` | +200 / −58 |
| `aurora_unified/registry.py` | +1 / −1 |
| `aurora_unified/tasks.py` | +7 / −1 |
| `aurora_unified/tests/admin_auth_test.py` | +5 / −5 |
| `aurora_unified/tests/admin_keys_test.py` | +2 / −2 |
| `aurora_unified/tests/admin_persist_test.py` | +1 / −1 |
| `aurora_unified/tests/auth_ui_test.py` | +1 / −1 |
| `aurora_unified/tests/control_center_test.py` | +4 / −4 |
| `aurora_unified/tests/dashboard_ui_test.py` | +1 / −1 |
| `aurora_unified/tests/guardian_test_container.py` | +2 / −1 |
| `aurora_unified/tests/make_fixtures.py` | +15 / −6 |
| `aurora_unified/tests/parity_test.py` | +2 / −1 |
| `aurora_unified/tests/phase2_test.py` | +21 / −10 |
| `aurora_unified/tests/supervisor_health_test.py` | +3 / −3 |
| `aurora_unified/tests/supervisor_test.py` | +3 / −3 |
| `aurora_unified/tests/supervisor_ui_test.py` | +3 / −3 |
| `aurora_unified/tests/worker_test_container.py` | +1 / −1 |
| `aurora_unified/visao_chat.py` | +31 / −21 |
| `aurora_unified/worker.py` | +98 / −14 |
| `dashboard/index.html` | +62 / −0 |
| `experimental/rc575/AURORA_BENCHMARKS.json` | +16 / −0 |
| `experimental/rc575/AURORA_CURRENT_STATE.md` | +6 / −0 |
| `experimental/rc575/AURORA_DEVELOPMENT_LOG.md` | +7 / −0 |
| `experimental/rc575/AURORA_MASTER_ROADMAP.md` | +5 / −1 |
| `experimental/rc575/AURORA_NEXT_ACTIONS.md` | +8 / −0 |
| `experimental/rc575/AURORA_RISK_REGISTER.md` | +13 / −0 |
| `experimental/rc575/rc_pdf.py` | +5 / −3 |
| `experimental/rc575/test_rc_ocr.py` | +1 / −1 |
| `requirements.txt` | +6 / −0 |
| `server/admin_api.py` | +1 / −1 |
| `server/main.py` | +17 / −2 |
| `server/v888_guardian.py` | +137 / −22 |

`requirements.txt`: o Genesis acrescenta `opentelemetry-api<1.46` (correção de compatibilidade do FastAPI) e `pypdfium2==5.15.2` (leitor de PDF; **sem aprovação comercial assinada**, ver `LICENSE_REGISTER.md`).

## Ficheiros só no Genesis, por pasta

- `aurora_unified/`: 51
- `aurora_unified/contracts/`: 18
- `aurora_unified/data/`: 1
- `aurora_unified/knowledge/`: 1
- `aurora_unified/reasoning/`: 5
- `aurora_unified/registry_data/`: 1
- `aurora_unified/tests/`: 56
- `aurora_unified/tools/`: 1
- `server/`: 3
