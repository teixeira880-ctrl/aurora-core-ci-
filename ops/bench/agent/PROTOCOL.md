# Avaliação do agente — protocolo agent-v1 (pré-registado antes de qualquer execução real)

Estado: **concluído** (agent-v1.2). O held-out foi corrido uma vez; ver o fim deste ficheiro. Este ficheiro fixa as regras antes do held-out.

## Conjunto
- `tasks_v1.jsonl`: 60 problemas pt-PT de aritmética em vários passos, em 5 modelos (tinta, betão, descontos com IVA, misturas, trabalho conjunto).
- Escrito pelo executor; não é um dataset público. Mede só se o agente (modelo + ferramenta exata) bate o modelo simples neste tipo de tarefa.
- Gerado por `make_tasks.py` com semente fixa; os oráculos são `Fraction`, calculados sem `exactmath` e sem os motores.
- sha256: `363f2a405e5fce011727fc93cbcd2bcf0902f33964f1753e6b097a030dc69bf9`.
- Divisão: 30 calib (índice par), 30 heldout (índice ímpar).

## Braços
Os dois braços usam o mesmo modelo e o mesmo runtime:
- **plain:** o modelo responde diretamente à pergunta.
- **agent:** `aurora_unified/agent.py`, com uma chave que só tem o scope `chat` (ferramenta `exact.eval`) e os orçamentos por defeito.

## Pontuação (`score.py`)
- O último número da resposta é a resposta.
- Está correta se `|x - oráculo| <= 0,006`.
- Os estados `fallback`, `budget_exhausted`, `repeated_call`, `tool_failed` e `denied` contam como errados.
- Registam-se também a taxa de falhas de formato (parse_failures), a distribuição dos estados e a latência.

## Regra de decisão
- **Calib:** pode ser usado para ajustar o prompt do agente.
- **Heldout:** corre uma única vez, com o prompt congelado.
- O agente só é considerado melhor se, no heldout, ganhar ao plain, emparelhado item a item, com McNemar exato p < 0,05.
- Mesmo assim, ligá-lo ao chat ou ao Auto é decisão do proprietário.
- Um resultado negativo também é registado.

## Alterações agent-v1.1 (2026-12-09, na calibração, antes de qualquer held-out)
A primeira calibração (v1) foi interrompida aos 7 itens do braço plain, porque mostrou três defeitos do protocolo, não do agente:
1. **Truncagem do plain:** o ag-010 atingiu os 600 tokens e perdeu o número final. `PLAIN_MAX` passa a 1536 e cada registo indica `truncated`.
2. **Avaliador:** "\frac{36}{13}" (LaTeX) era lido como 13. O `score.py` passa a ler `\frac`, `\dfrac` e `\tfrac` como a/b (com teste).
3. **Orçamento de tempo do agente:** neste runtime de CPU, cada chamada ao modelo leva 30 a 80 s, e o limite de 120 s do produto mediria a velocidade do CPU. Nesta avaliação usa-se `wall = 900 s`, que fica registado em cada registo. Os passos (6) e os tokens (6000) não mudam.
Mudança no agente: `{"answer": 2.77}` (número) passa a ser aceite como resposta. Antes era falha de formato. Booleanos e null continuam recusados.
Os 7 registos da v1 ficam guardados à parte e não entram em nenhum resultado.

## Alterações agent-v1.2 (2026-12-09, na calibração, antes de qualquer held-out)
- **Resultado da calibração v1.1** (`docs/universal/evidence/agent/calib_v1_1/`): o agente acertou 11/30 e o plain 25/30 (re-avaliados com o avaliador v1.2). O agente terminou em 22 respostas, 6 fallbacks e 2 chamadas repetidas, com 21 falhas de formato. Fica como linha de base.
- **Avaliador:** a leitura de pontos de milhar só se aplica quando não há ambiguidade, ou seja, com dois ou mais grupos ou com vírgula decimal, e nunca seguida de outro dígito. Antes, "45.882353" era lido como 353 e "1.875" como 1875. O relatório re-avalia sempre as respostas gravadas.
- **Registo:** cada item do braço agent passa a guardar o texto bruto de cada turno do modelo (`turns`), para diagnóstico.
- **Teto de afinação**, fixado antes de afinar: no máximo **duas** novas execuções do braço agent na calibração, depois do diagnóstico. A seguir, o held-out corre uma única vez e é reportado, seja qual for o resultado da calibração.
- **Potência:** com o plain em 25/30, para cumprir a regra no held-out o agente teria de ganhar cerca de 6 itens sem perder nenhum. Um resultado nulo é o mais provável.

### Diagnóstico e 1.ª re-execução (de 2 permitidas)
O diagnóstico (`turns`, sem alterar o agente) é determinístico: deu o mesmo 11/30. Defeitos encontrados no texto bruto:
- uma chaveta a mais no fim do JSON (`}}}`);
- `{"answer": 51/25}`, que não é JSON válido;
- resposta só com um número depois do resultado da ferramenta;
- `\\n` literal dentro do programa, que dava erro de sintaxe e chamada repetida.

Também há erros de formulação do modelo: nas tarefas de rendimento devolve a taxa combinada (13/36) em vez do tempo; nas misturas devolve a quantidade em vez da concentração.

Alterações da 1.ª re-execução:
- O parser aceita os três primeiros casos.
- O `exact.eval` trata `\n` literal como quebra de linha.
- A descrição da ferramenta passa a usar as regras do prompt medido da faixa exata: operadores e funções, uma atribuição por linha, nomes descritivos e `answer`. Acrescenta a instrução de confirmar que o valor responde ao que foi perguntado.

### Resultado da 1.ª re-execução e congelamento
Resultado na calibração: agente 23/30, plain 25/30. O agente ganhou em 4 itens e perdeu em 6 (McNemar p = 0,75). Não houve fallbacks nem falhas de formato (`docs/universal/evidence/agent/calib_v1_2_r1/`).

As 7 falhas restantes são erros de formulação do modelo: em 6, a área das paredes nas tarefas de tinta; em 1, a mistura. A ferramenta não os corrige. Afinar o prompt para estes padrões seria ajustar a este conjunto.

**A 2.ª re-execução não é usada.** O agente, o avaliador e o runner ficam congelados (hashes em `frozen_sha256.txt`). O held-out corre uma única vez.

## Resultado do held-out (corrido uma vez, 2026-12-09)
Os hashes congelados foram verificados antes do relatório. Houve 30/30 registos por braço, sem erros de transporte. `docs/universal/evidence/agent/heldout_v1_2/`.

| Braço | Corretas | Estados | Mediana (s) |
|---|---|---|---|
| plain | 23/30 | 30 respostas, 0 truncadas | 48,7 |
| agent | 20/30 | 29 respostas, 1 chamada repetida, 0 falhas de formato | 14,1 |

O agente ganhou em 4 itens e o plain em 7 (McNemar exato p = 0,55). **O agente não é melhor do que o modelo simples neste conjunto.** Pela regra, não é ligado ao chat nem ao Auto. A única vantagem observada é a latência, porque o programa é mais curto do que a explicação: isso não é um critério de decisão pré-registado.

### Análise das falhas no held-out (descritiva, sem alterar o avaliador)
- **Agente (10 falhas):**
  - 9 são de formulação do modelo:
    - 6 na tinta (área das paredes errada);
    - 3 nas misturas (percentagem multiplicada por 100 duas vezes: "3200" em vez de 32).
  - 1 chamada repetida (rendimento). Não se encontrou nenhum artefacto do avaliador.
- **Plain:** 2 das 7 falhas são artefactos do avaliador ("2 horas e 40 minutos" é lido como 40; "1393{,}2" é lido como 2). Com essas respostas aceites, o plain teria 25/30. A conclusão (agente não melhor) não muda.
- **Orçamento de tempo:** o item mais lento do agente no held-out levou 19 s. O limite de 120 s do produto teria dado o mesmo resultado; o limite de 900 s desta avaliação não influenciou nada.
- **O que mudou entre 11/30 e 23/30 na calibração:** além das correções de formato, a 1.ª re-execução reescreveu a descrição da ferramenta, com as regras da faixa exata e a instrução de confirmar que o valor responde ao pedido. Essa instrução não faz parte do prompt medido da faixa exata, por isso a subida não se deve só às correções de formato.
