# Regressão completa — HEAD d72c98c (Linux, contentor de desenvolvimento)

Executada com `full_regress.sh` (scratchpad do executor) após o held-out do Reasoning Engine. Tipo: testes automáticos locais; nenhuma inferência real nesta regressão.

| Componente | Comando / suíte | Resultado |
|---|---|---|
| Unified (unidades, inclui test_reasoning e test_code_exec; RealSandbox com o backend Linux via `CODE_SANDBOX_TEST=ops/bench/sandbox.py`) | `unittest test_*` em `aurora_unified/tests` | 305 testes, OK (6 skipped: dependências dev-only e STT sem modelo) |
| RealSandbox com backend WASI (repetido à parte em fb7733e; código igual) | `CODE_SANDBOX_TEST=ops/sandbox_wasi/sandbox_wasi.py unittest test_code_exec.RealSandbox` (interpretador com wasmtime) | 7/7 OK |
| Bench sandbox | `unittest ops/bench/test_sandbox.py` | 14 testes, OK |
| Bench agent score | `cd ops/bench/agent && unittest test_score` | 2 testes, OK |
| Bench reason score | `cd ops/bench/reason && unittest test_score` | 6 testes, OK |
| Bench geral | `unittest discover` | 18 testes, OK (5 skipped) |
| smoke_clone, buffered_sse, revocation, admin_auth, phase2_units, build_ifc, build_dwg | baseline | rc=0 |
| Laboratório (experimental) | baseline | 97 testes, **1 erro**: `test_rc_creative` não importa `cv2` (OpenCV ausente no Python do sistema). Dependência de ambiente: o baseline usa o Python do sistema e não o interpretador do laboratório que o `ops/lab/setup_lab_runtime.sh` pede (com opencv-python-headless). Em 130b06a o mesmo teste falhava pelo mesmo motivo, com mais 30 erros de outra origem já documentados. A reprodução do laboratório em Linux com OpenCV não foi validada nesta ronda. |
| Supervisor | baseline | SKIPPED (exige `FAKE_OLLAMA`, simulação não fornecida) |
| Gate B | admin_keys 94/94, admin_persist 10/10, guardian 14/14, channels rc=0 | OK |

Nota: a primeira execução de bench_units reportou um erro de importação porque o script invocava `ops/bench/agent/test_score.py` por caminho sem `score` no `sys.path`; repetido a partir do diretório do teste (tabela acima). Esse teste e `ops/bench/reason/test_score.py` foram corridos à parte (linhas acima). O script do executor ainda não os corre a partir da pasta certa.

Processos residuais (uvicorn :8100, run_gateway.py) detetados no pós-check e terminados.

Integridade em fb7733e: `ops/integrity_manifest.sha256` confere sem diferenças. `FROZEN_stage2_sha256.txt` difere apenas em `ops/bench/reason/PROTOCOL.md`, que desde o freeze (d72c98c) só recebeu acréscimos (+8/−0: secção do resultado held-out, escrita depois da execução). Os restantes 23 ficheiros congelados mantêm-se inalterados.
