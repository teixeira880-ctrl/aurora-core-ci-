# Benchmark de inteligência — estado

## Medido (inferência real em CPU, protocolos congelados, linha de inteligência)
| Suite | Resultado | Evidência |
|---|---|---|
| Geral (GSM8K, ARC-C, MMLU, HumanEval, MBPP; held-out n = 300) | aurora-pro 223/300 contra aurora-fast 180/300 (McNemar p < 0,0001); router sem ganho sobre o modelo único | `docs/universal/evidence/bench/heldout/README.md` |
| Agente de ferramentas (held-out 30) | agente 20/30 contra modelo sozinho 23/30 (p = 0,55) | `docs/universal/evidence/agent/` |
| Reasoning Engine (held-out 64) | 5 contra 11 erradas (p = 0,016), mas 9 corretas perdidas, acima da margem de 4: **rejeitado** | `docs/universal/evidence/reason/heldout/` |
| Memória (recuperação, pt-PT) | embeddings 37/44 contra lexical 25/44 (p = 0,0018, análise post hoc) | `docs/universal/evidence/memory/` |

Estes resultados foram obtidos com o Qwen3-4B Q4 em CPU. **Não descrevem o modelo de produção ("qwen4") nem a GPU.**

## Medido pelo colaborador da produção (não reproduzido)
- Exame fase 0: 240 perguntas reservadas e cifradas mais 60 de desenvolvimento, com McNemar e Holm (`ops/fase0`, `ea23d11`). O código e os testes estão no Genesis. Os resultados não estão no repositório em forma verificável aqui.
- Regressão de 24 casos pelo gateway (`ops/regressao`, "24/24"): exige o servidor.

## Regressão de software do Genesis (este contentor, sem modelo)
| Commit | Unified | ops | Bancos | Gate B | Linha de base |
|---|---|---|---|---|---|
| `bbbf1bc` (produção) | 12 OK | 10 suites; `test_extras` 1 falha (poluição de teste) | — | — | ensaio de clone 1/3 falhou |
| `66fee1a` (Genesis) | 552 OK (8 ignorados) | todas as suites OK | agente, raciocínio, geral e sandbox OK | 94/94, 10/10, 14/14, 5/5, canais OK | ensaio de clone OK; lab 97 com 1 erro (`cv2`)*; pytest 33 (1 intermitente explicado) |
| `af89250` (Genesis) | 554 OK (8 ignorados) | todas as suites OK; `test_extras` 31 | agente, raciocínio, geral e sandbox OK | 94/94, 10/10, 14/14, 5/5, canais OK | ensaio de clone OK; lab 97 com 1 erro (`cv2`)*; pytest 33 OK |

\*O laboratório depende de um `.runtime` (python.wasm e wasmtime, fora do git) copiado de outra árvore de trabalho; num clone limpo dá 89 testes com 31 erros.

Evidência: `evidence/regress_bbbf1bc/`, `evidence/regress_66fee1a/`, `evidence/regress_af89250/`. Nenhuma linha desta tabela envolve inferência real.

## Falta (pedido na missão)
- Comparação com modelos externos em condições equivalentes.
- Benchmark congelado de pt-PT, FR e EN.
- Ciência e engenharia com oráculos determinísticos (existe uma semente C360).
- Seleção de ferramentas, fidelidade às fontes, segurança, alucinação e abstenção fora da matemática.
- Energia, VRAM e custo por pedido na GPU.

**Não iniciado nesta ronda: exige a GPU de produção ou orçamento de computação.**

Nenhuma afirmação de superioridade sobre ChatGPT, Claude ou Gemini é sustentada pela evidência existente.
