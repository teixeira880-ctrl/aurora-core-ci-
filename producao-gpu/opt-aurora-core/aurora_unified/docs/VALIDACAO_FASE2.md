# Validação da fase 2 — o que foi testado, onde e com quê

Data: 2026-12-02. Ambiente de execução: **contentor Linux (nuvem)**. **Nada foi executado no Windows do Acer.**
Nenhuma capacidade passa a AVAILABLE por estes testes: só o ledger escrito por `AURORA.ps1 test` no Acer o faz (e só para o build atual).

## Resultados (105 à data da aprovação; 114 agora)
| Suite (`aurora_unified\tests\`) | Passou | Componentes REAIS | Componentes SIMULADOS |
|---|---|---|---|
| `guardian_test_container.py` | 14/14 | código real do núcleo (Guardian, fila justa, leases, `/v1/core/ask`) | Ollama (stub, `STUB_DELAY=2`) |
| `worker_test_container.py` | 15/15 | motores RC5.9 reais: PDFium, Tesseract (eng), `rc_pdf`, `rc_ocr`, `rc_table`, `rc577_science`, `rc59_research` | entradas sintéticas (fixtures geradas) |
| `phase2_test.py` | 45/45 à aprovação → **49/49** | gateway real, worker real, núcleo real | LLM e visão (stub2 em vez de Ollama/qwen3-vl), PDFs/imagens sintéticos |
| `parity_test.py` (regressão fase 1) | 31/31 | gateway e núcleo reais | Ollama (stub) |
| `worker_cancel_test_container.py` (**novo**) | 5/5 | mecanismo de morte de árvore de processos (Linux) | o "trabalho" é um `sleep` sintético (`AUA_WORKER_TEST_OPS=1`, só num worker de teste na 8012) |
| **Total** | **105 → 114** | | |

Novos desde a aprovação (+9): 3 de isolamento por identidade do servidor, 1 de cancelamento no gateway (cliente sai → vaga do núcleo libertada), 5 de cancelamento efetivo no worker.

## Não validado (exige o Acer)
Ollama real; `qwen3-vl` (visão); `bge-m3` (embeddings); `ifc.exe`/`dwg.exe`; tempos reais; cancelamento **dentro do Ollama** (só observado que a ligação fecha; não que a GPU/CPU pára — ver `docs\PENDENTES.md`); os scripts PowerShell (nenhum foi executado); `taskkill /T` (Windows) — o equivalente Linux foi testado, o caminho Windows não.
O ledger existente no Acer (5 entradas, build 0.1.0) deixa de contar como AVAILABLE no build 0.3.0 (o núcleo mudou): voltam a AVAILABLE ao correr `AURORA.ps1 test`.
