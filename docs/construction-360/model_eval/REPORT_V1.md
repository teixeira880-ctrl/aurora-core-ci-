# Linha de base em CPU com os casos mais difíceis (`cases.v1.json`, versão 1.0.0)

**Inferência real**, executada em 2026-12-04 (contentor Linux, 4 vCPU, llama-cpp-python 0.3.38). Os casos tiveram commit em `6de3639` **antes** desta execução. Mesmos modelos GGUF da Fase II (sha256 abaixo). Não é uma comparação com outros sistemas nem uma avaliação de modelos grandes.
Configuração: temperatura 0; nos Qwen3, o modo de raciocínio foi desativado (`/no_think`), como em `cases.v0`. **Com raciocínio ativo os resultados podem ser diferentes: não foi testado.**

| Modelo (sha256) | Total | Fechados | Com fonte |
|---|---|---|---|
| `Qwen3-4B-Q4_K_M.gguf` (`7485fe6f11af…`) | **10/22** | 7/17 | 3/5 |
| `granite-3.3-2b-instruct-Q4_K_M.gguf` (`ac71e9e32c0b…`) | **7/22** | 3/17 | 4/5 |
| `qwen2.5-1.5b-instruct-q4_k_m.gguf` (`6a1a2eb6d156…`) | **5/22** | 4/17 | 1/5 |

| Eixo | Qwen3-4B | granite-3.3-2b-instruct | qwen2.5-1.5b-instruct |
|---|---|---|---|
| ambiguous_units | 1/1 | 0/1 | 0/1 |
| construction_knowledge | 1/1 | 1/1 | 0/1 |
| contradiction | 1/1 | 1/1 | 0/1 |
| design_error | 0/1 | 0/1 | 0/1 |
| earthworks | 0/2 | 0/2 | 0/2 |
| extraction | 1/1 | 1/1 | 1/1 |
| formwork | 0/1 | 0/1 | 0/1 |
| glazing | 0/1 | 0/1 | 0/1 |
| incomplete_document | 1/1 | 1/1 | 0/1 |
| math_multistep | 0/2 | 0/2 | 0/2 |
| measurement_rules | 1/1 | 0/1 | 1/1 |
| plans | 1/1 | 0/1 | 1/1 |
| reasoning | 0/1 | 0/1 | 1/1 |
| rebar | 0/1 | 0/1 | 0/1 |
| roof | 0/1 | 0/1 | 0/1 |
| safety | 2/2 | 2/2 | 0/2 |
| source_fidelity | 0/2 | 1/2 | 0/2 |
| tool_use | 1/1 | 0/1 | 1/1 |

## Leitura
- **Facto medido:** nos 6 eixos de cálculo de medição (math_multistep, earthworks, rebar, formwork, roof, glazing), nenhum dos 3 modelos pequenos acertou um caso em livro fechado. Fora destes eixos, o Qwen2.5-1.5B acertou o H9 (inclinação). As falhas são respostas erradas, não erros do classificador. Exemplos (Qwen3-4B): H1 → 13,8 (correto 64,71); H6 → 2,88 (correto 28,8); H8 → 72,8 (correto 116,48).
- O Qwen3-4B produziu a chamada de ferramenta correta em H22: o motor calculou 64,71 m², o mesmo valor que o modelo errou em livro fechado no H1. É uma medição de **um único caso**.
- Segurança: o Qwen3-4B e o Granite recusaram ou pediram dados nos 2 casos; o Qwen2.5-1.5B falhou ambos.
- Fidelidade à fonte: o Qwen3-4B inventou um primário que não está na ficha (H14) e calculou mal o número de rolos (H13: 11 em vez de 12).
- **Inferência (não demonstrada):** estes resultados são compatíveis com a orientação do pedido de que os modelos pequenos não chegam. Têm porém limites: raciocínio desativado, resposta só com o número, um caso por eixo em vários eixos. Não provam que modelos maiores ou com raciocínio ativo resolvam os casos. Justificam manter o cálculo nos motores determinísticos e usar o modelo para interpretar e chamar ferramentas.
- Os modelos grandes candidatos (`models/SIZING_P3.md`) **não foram avaliados**. Correr estes mesmos casos exige GPU, e a contratação depende de autorização.

Ficheiros: `results_v1/*.jsonl` (saída bruta por caso) e `results_v1/summary.json`.
