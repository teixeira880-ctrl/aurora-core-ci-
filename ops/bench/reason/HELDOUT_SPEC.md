# Especificação do held-out reason-v1 (dada ao autor independente; o executor não lê os itens)

Ficheiro: `ops/bench/reason/heldout_v1.jsonl`, com um objeto JSON por linha e **72 itens**: 12 por domínio.

## Campos de cada item
- `id`: "rh-001" … "rh-072".
- `domain`: um de "math", "engineering", "finance", "logic", "programming", "interpretation".
- `structure`: etiqueta curta da estrutura do problema (p. ex. "juro_composto_mensal"). **No máximo 2 itens com a mesma etiqueta.**
- `question`: o enunciado em português de Portugal, autossuficiente. Para respostas numéricas, indica a unidade pedida e o arredondamento, se houver.
- `answer_type`: "number", "choice" ou "code".
- `answerable`: true ou false.
- `solution`: código Python 3 que define `solve()` e só usa `fractions.Fraction` e `math`.
  - `solve()` devolve um `Fraction` ou `int` para "number", a letra para "choice" e a string "SEM_DADOS" quando `answerable` é false.
  - Para "code", define `ref` (a implementação de referência) e `TESTS`, uma lista de strings `assert` que chamam a função pelo nome pedido.
- `function_name`: só para "code".
- **Não inclui a resposta numérica no item.** A resposta é calculada por `solve()`.

## Domínios
- **math, engineering, finance, interpretation (12 cada):**
  - 10 com resposta e **2 sem dados suficientes**: falta um valor indispensável e a resposta correta é `SEM_DADOS`.
  - Problemas de 2 a 5 passos com números realistas. Nada de problemas de uma só operação.
  - **math:** aritmética, proporções, percentagens, geometria e taxas.
  - **engineering:** obra e construção. Pelo menos 5 com fórmulas correntes: área de paredes para pintura, volume de betão, momento máximo de viga simplesmente apoiada, contagem de blocos de alvenaria, perda de carga de Darcy-Weisbach, conversão de unidades e tempo de reverberação de Sabine. Dá todos os coeficientes necessários.
  - **finance:** juros, descontos sucessivos, IVA, amortizações simples e médias ponderadas.
  - **interpretation:** enunciados com dados irrelevantes, unidades mistas que é preciso converter ou uma pergunta sobre uma grandeza que não é a mais óbvia.
- **logic (12):** `answer_type` "choice". Problemas finitos e pequenos (ordenações, verdadeiros/mentirosos, atribuições com restrições), com 4 opções A–D no texto e exatamente uma correta. O `solve()` enumera as possibilidades e devolve a letra.
- **programming (12):** `answer_type` "code". O enunciado dá a assinatura, a descrição e 2 exemplos. `TESTS` tem pelo menos 6 asserts, com casos limite. Só biblioteca padrão.

## Regras
- Itens originais, sem copiar conjuntos públicos (GSM8K, MBPP, HumanEval, MMLU, etc.).
- Sem acesso à internet.
- Cada `solve()` tem de correr sem erros e de forma determinística.
- No fim, corre todos os `solve()` e os `TESTS` contra `ref`, e reporta só as contagens: quantos itens, quantos `solve()` correram, quantos testes passaram. **Não reportes o conteúdo dos itens.**
