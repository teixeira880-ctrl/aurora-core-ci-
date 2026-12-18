# Regressão completa no HEAD 130b06a (2026-12-09)

A verificação prévia não encontrou processos órfãos nem portas ocupadas (`precheck.txt`). Durante o Gate B, a árvore tinha 4 ficheiros de documentação alterados e ainda sem commit: o `.md` desta ronda, que não é código.

| Suíte | Resultado |
|---|---|
| `aurora_unified/tests` (todos os `test_*`, com a sandbox real `CODE_SANDBOX_TEST`) | 279 OK, 6 ignorados |
| `ops/bench/test_sandbox.py` | 14 OK |
| `ops/bench/agent/test_score.py` | OK quando corrido a partir da sua pasta. No script desta regressão falhou o import (`No module named 'score'`) por causa do diretório de trabalho; não é um defeito |
| `ops/bench/general/test_general` | 18 OK, 5 ignorados |
| Ensaio de clone (`ops/smoke_clone.py`) | rc=0 (`smoke_clone.log`) |
| buffered_sse, revocation, admin_auth, phase2_units | rc=0 |
| Builds .NET ifc e dwg | rc=0 |
| Gate B: test_p2 | 119 OK |
| Gate B: parity | 31/31 |
| Gate B: phase2 | 48/49 (falha conhecida: upload >12 MB → 413) |
| Gate B: worker | 15/15 |
| Gate B: worker_cancel | 5/5 |
| Gate B: admin_keys | 94/94 |
| Gate B: admin_persist | 10/10 |
| Gate B: guardian | 14/14 |
| Gate B: channels | rc=0 |
| supervisor | Ignorado (o runner precisa de `FAKE_OLLAMA`) |

**Lab (`experimental/rc575`): não executável neste contentor.**
- Com `python3`: 30 erros por falta de `wasmtime` e 1 por falta de `cv2`.
- Com um venv que tem as dependências: 30 erros por falta do runtime `.runtime/python.wasm` e 1 por `SystemRoot` (Windows).
- O lab não mudou desde a importação (`785b8da`), por isso não é uma regressão desta ronda. Também não é evidência de que o lab funcione.

**Processos no fim:** ficaram um uvicorn na porta 8100 e um `run_gateway.py`, deixados pela suíte do Gate B, como na execução anterior (`gate_b_rerun_d33f319`). Foram terminados depois.

**`data/route_table.json`:** o ensaio de clone passou. O `.gitignore` continua a ignorar `keys.json` e os outros ficheiros de runtime exigidos por `ops/FINALIZE_GIT_RELEASE.ps1`. O manifesto é verificado por `INSTALL_AURORA.ps1` e `APPLY_UPDATE.ps1` sobre a árvore instalada, que passa a incluir o ficheiro. Não foi verificado no Acer.
