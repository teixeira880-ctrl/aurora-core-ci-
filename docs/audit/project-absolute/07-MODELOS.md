# Comparação de modelos

**Nenhum modelo foi executado nesta auditoria** (N/V). A comparação baseia-se no manifesto, nas licenças em `config/licenses/` e em preços públicos datados. A qualidade tem de ser medida com o benchmark B4 ([05](05-BENCHMARKS.md)).

## Modelos locais atuais (`models/manifest.json`)

| Modelo | Papel | Classe | Observação |
|---|---|---|---|
| granite3.3:2b | `aurora-fast` | 2B | Rápido; adequado para classificação e extração simples |
| qwen3:4b-instruct-2507 Q4_K_M | `aurora-pro`, planeamento | 4B, 4 bits | É o modelo "pro" da plataforma: pequeno para raciocínio, contratos ou código |
| qwen3-vl:4b Q4_K_M | Visão no worker | 4B VL | **Sem ficheiro em `config/licenses/`** (F25) |
| bge-m3 | Embeddings | — | Multilingue; adequado para RAG em PT |
| granite3.3:8b, mistral:7b, qwen2.5:7b, qwen2.5-coder:7b, qwen3:4b | Adicionais no Acer / laboratório | 7–8B | Não usados pelo Gateway |

**Avaliação.** Para o pedido do utilizador (raciocínio, código, agentes, documentos jurídicos e financeiros), modelos de 2–8B em 4 bits **não chegam como motor único**. Servem bem para triagem, extração estruturada, resumos curtos e embeddings, que é exatamente o papel que o padrão "LLM interpreta, motor calcula" lhes atribui.

## Opções de evolução

| Opção | Vantagens | Desvantagens | Quando |
|---|---|---|---|
| A. Manter 2–8B locais | Custo marginal ~0, dados locais | Teto de qualidade baixo | Triagem e extração |
| B. Modelos abertos de 14–32B (ou MoE) em GPU de 48–96 GB | Melhor raciocínio, dados sob controlo | Exige GPU dedicada; débito a medir (B3) | Depois de B3 e B4 provarem ganho |
| C. API externa (ex.: família Claude) por política | Qualidade de topo em raciocínio, código e agentes; sem capex | Custo por token; dados saem; dependência de fornecedor | Tarefas difíceis e de baixo volume |
| **D. Híbrido com router** (recomendado) | Custo controlado; qualidade onde importa | Mais complexidade (router + política por organização) | Arquitetura alvo ([03](03-ARQUITETURA-FUTURA.md)) |

## Preços de referência da API Claude

Fonte: tabela de preços da documentação Anthropic em cache na ferramenta de desenvolvimento, datada de 2026-11-03 e consultada em 2026-12-03. Confirmar antes de orçamentar.

| Modelo | Entrada $/MTok | Saída $/MTok |
|---|---|---|
| Fable 5.2 | 8 | 40 |
| Opus 5.5 | 4 | 20 |
| Sonnet 5.5 | 2 | 10 |
| Haiku 5.5 | 0,10 | 0,50 |

**Exemplo paramétrico** (estimativa, não é medição). Uma tarefa "difícil" típica com 3 k tokens de entrada e 800 de saída custa:

- Sonnet 5.5: 3 000×2/10⁶ + 800×10/10⁶ ≈ **0,014 $**
- Opus 5.5: ≈ 0,028 $
- Haiku 5.5: ≈ 0,0007 $

Com 10 000 tarefas difíceis por mês, o custo fica entre ≈ 140 e 280 $/mês. O cache de prompts e o batch reduzem estes valores; os montantes não foram medidos.

## Recomendação

1. Manter os modelos locais pequenos para triagem, extração e embeddings.
2. Fazer o B4 com os locais atuais, um aberto de 14–32B (alugado à hora) e um modelo de API.
3. Decidir o router por tarefa com base em exatidão × custo medidos.
4. **Em nenhum cenário** os números de engenharia vêm do modelo. Vêm sempre do motor ([06](06-MOTORES-CALCULO.md)).
5. Acrescentar a licença do `qwen3-vl` e rever as licenças de cada modelo antes de uso comercial.
