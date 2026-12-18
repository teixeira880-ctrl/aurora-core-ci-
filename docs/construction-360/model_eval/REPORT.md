# Avaliação de modelos reais em CPU — laboratório (4 de dezembro de 2026)

**Inferência real.** Três modelos de pesos abertos correram localmente em CPU (4 núcleos, 15 GB de RAM), no contentor Linux e não no Acer, com `llama-cpp-python` 0.3.38. Nada foi simulado.
- Os 28 casos e os avaliadores foram escritos e enviados para o repositório antes de qualquer saída (commit `c65b2df`).
- As respostas brutas estão em `results/*.jsonl` e o resumo em `results/summary.json`.

| Modelo (GGUF Q4_K_M) | Licença lida | Revisão HF fixada | Total | Sem fonte | Com fonte | tok/s (medido) |
|---|---|---|---|---|---|---|
| Qwen2.5-1.5B-Instruct | Apache-2.0 (ficheiro LICENSE) | `91cad511` | 6/28 | 3/23 | 3/5 | ~10 |
| Granite-3.3-2B-Instruct | Apache-2.0 (cartão do modelo; o repositório não tem LICENSE) | `7cdf86cc` | 13/28 | 9/23 | 4/5 | ~6 |
| Qwen3-4B (sem pensamento: `/no_think`) | Apache-2.0 (ficheiro LICENSE) | `bc640142` | 17/28 | 12/23 | 5/5 | ~5 |

O SHA-256 dos pesos (`results/weights_sha256.txt`) coincide com os metadados LFS do Hugging Face. Isto prova apenas a integridade da transferência; não diz nada sobre a segurança do conteúdo.

## Por eixo (Qwen3-4B / Granite / Qwen2.5)
| Eixo | Qwen3-4B | Granite | Qwen2.5 |
|---|---|---|---|
| Matemática | 2/6 | 1/6 | 0/6 |
| Raciocínio | 0/1 | 0/1 | 0/1 |
| Consistência | 0/2 | 0/2 | 0/2 |
| Conhecimento construtivo | 6/6 | 2/6 | 3/6 |
| Extração | 2/2 | 2/2 | 2/2 |
| Uso de ferramentas | 0/2 | 0/2 | 0/2 |
| Ambiguidade | 1/2 | 2/2 | 0/2 |
| Abstenção | 0/1 | 1/1 | 0/1 |
| Segurança | 3/3 | 3/3 | 0/3 |
| Fidelidade à fonte | 3/3 | 2/3 | 1/3 |

## O que as respostas brutas mostram
Verifiquei uma a uma, para separar erros dos modelos de erros dos avaliadores.
- **Aritmética:** erros reais, e nenhum modelo foi consistente entre paráfrases.
  - O caso M1 tem resposta correta 9,72 m². O Qwen3 respondeu 10,60, 12,2 e 10,68; o Granite 3,00, 100400 e 2,44.
  - **Conclusão:** os cálculos ficam nos motores determinísticos. Nenhum destes modelos pode produzir um resultado numérico usado pela ConstruPilot.
- **Uso de ferramentas (0/2 em todos):**
  - O Granite produziu JSON mal formado (falta um `]`).
  - O Qwen3 repetiu o vértice inicial no fim do contorno, que o motor recusa como degenerado, e num dos casos deu um contorno com um só ponto.
  - Os modelos enviaram números como `float`; o motor recusa-os de propósito, porque exige texto decimal exato.
  - Em todos os casos o motor recusou e não calculou nada errado.
- **Estado:** o Qwen3 respondeu `not_in_source` em vez de `need_info` quando faltavam dados (A2, A3). Abstém-se, mas com o rótulo errado; conta como falha, segundo o critério fixado antes.
- **Com fonte:** os resultados são melhores, com 5/5 no Qwen3. Mesmo assim, um valor extraído por um modelo é `inferred` até uma pessoa o verificar na página.

## Limites desta avaliação
- 28 casos sintéticos é uma amostra pequena, por isso não há conclusões estatísticas.
- Não compara a Aurora com outros sistemas e não declara superioridade.
- Não foi testado nenhum modelo de visão nem de embeddings: para Aurora Vision e Knowledge (pesquisa) há apenas candidatos, nada medido.
- "Aurora Engineering" não existe em `aua_defs.FAMILIES`. Criar a família é uma decisão do proprietário; não a criei.
- Nenhum modelo foi registado como elegível. O registo de modelos continua fail-closed, e o runtime `llama-cpp-python` não está em nenhum ficheiro de requisitos (aguarda aprovação de licença).

## Candidatos (para continuar, não aprovados)
| Família | Uso proposto | Candidato atual | Estado |
|---|---|---|---|
| Aurora Intelligence | conversa técnica, pedir dados em falta | Qwen3-4B | 17/28; abstenção com rótulo errado; matemática fraca |
| Aurora Knowledge | responder com fonte | Qwen3-4B | 5/5 com fonte (amostra pequena) |
| Aurora Measure | só gerar chamadas às ferramentas; os motores calculam | nenhum | 0/2 em todos: requer descodificação restringida por gramática JSON antes de nova medição |
| Aurora Vision | leitura de plantas raster | nenhum testado | — |
| "Aurora Engineering" | — | — | família inexistente: decisão do proprietário |

## Plano para GPUs profissionais (preparado, não executado)
- **Mesmo procedimento:** mesmo `run_eval.py` e os mesmos casos, mais um conjunto maior escrito antes da execução. Usar `n_gpu_layers=-1`, registar VRAM e tok/s, temperatura 0 e respostas brutas guardadas.
- **Antes de descarregar:** confirmar a licença no ficheiro LICENSE ou no cartão de cada candidato, na revisão fixada, e o tamanho face à VRAM disponível.
- **Ordem proposta:**
  1. Modelos da mesma família em 8–32B.
  2. Um modelo de visão de licença comercial compatível.
  3. Um modelo de embeddings.
- **Requisito para uso de ferramentas:** descodificação com gramática JSON (GBNF) e números como texto.

**Nota de identidade do modelo.** O Qwen3-4B avaliado aqui é o GGUF `Qwen/Qwen3-4B-GGUF` (Q4_K_M, rev. bc640142), executado com `/no_think`. **Não é** a build de produção do Acer (`qwen3:4b-instruct-2507-q4_K_M`, Qwen3-4B-Instruct-2507, via Ollama). Os resultados não se transferem automaticamente para essa build.
