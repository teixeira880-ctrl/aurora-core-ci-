# Aurora vs gpt-5.5 — 17/12/2026 (Aurora: leitor v6, visão do chat v3, guia de ferramentas, Ollama 3 em paralelo)

| Teste | Aurora | gpt-5.5 |
|---|---|---|
| Conflans só imagem (3 plantas × 2 resoluções × 2 execuções, 172 valores) | 148 certos, **0 errados**, 24 "a confirmar", repetível | 162 certos, **8 errados** (1,23; 2,23; 1,73; 2,29), muda entre execuções |
| PDFs com texto (Conflans, Courneuve, Ponta Delgada) | iguais, 0 inventados | iguais |
| Prédio de 6 apartamentos (PDF sintético, 39 valores) | 39/39, nomes 33/33, escala 1:100 | — |
| Prédio digitalizado (PNG com ruído e rotação) | 13/13, 0 errados | — |
| Moradia 12 × 9 (DXF sintético) | 10/10, nomes 9/9, cotas 12 e 9 m | — |
| DXF Courneuve (20 planos) | 69 áreas, todas com nome, iguais ao PDF | — |
| DXF Warehouse (54 MB) | 81 áreas (inclui 2020 m² e 42,254 m²), 16 s | — |
| DWG Nexity | não lido (falta conversor DWG) | — |
| 120 ferramentas reais (~59k tokens), 24 pedidos | 12–14/24, 0 erros, mediana 5–7 s | 14/24, mediana 3 s (36k tokens) |
| Raciocínio geral (20 perguntas) | 20/20 (2 marcadas erradas por formato: "9 000", "yes." com explicação) | 20/20 |
| Chat com imagens | qwen4: várias imagens, ferramentas no mesmo turno (OpenAI e Anthropic), json_schema válido, FR/PT; números não confirmados marcados "(a confirmar)" | — |
| 6 pedidos em simultâneo | 6,4 s (antes 10,2 s) | — |

Regressão do gateway 24/24 em todas as instalações.
