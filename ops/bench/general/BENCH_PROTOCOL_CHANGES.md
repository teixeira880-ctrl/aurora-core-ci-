# Alterações ao protocolo do benchmark geral

| Versão | Data | Quando | Alteração | Motivo |
|---|---|---|---|---|
| general-v1 | 2026-12-09 | Antes de qualquer resultado | Protocolo inicial | — |
| general-v2 | 2026-12-09 | Durante o piloto | O HumanEval mantém as funções auxiliares do enunciado quando o modelo devolve a função inteira | Sem elas, as soluções canónicas de HumanEval/10, /32, /38 e /50 falhavam. Erro do avaliador, não do modelo |
| general-v3 | 2026-12-09 | **Depois do piloto. Os 20 itens do piloto por suite são um terço da calibração**, por isso a calibração não é cega a esta decisão | Aceita código sem bloco delimitado quando a resposta começa por `def`, `class`, `import`, `from … import` ou `@`. Ignora um bloco `<think></think>` vazio no início | O braço pro respondia com código sem bloco. No piloto, 13 das 20 respostas MBPP ficaram "não analisadas": accuracy 0,10 com v2 e 0,70 com v3. Os outros casos sem bloco continuam a ser `None` |
| general-v4 | 2026-12-09 | Durante a calibração, **antes de existir qualquer registo `gsm8k_exact`** | Em `gsm8k_exact`, uma resposta sem bloco conta como programa só se a resposta inteira passar na gramática do `exactmath`. Prosa misturada com código continua a dar "não analisado" | Mesma assimetria da v3: o template pede um bloco e o braço pro tende a omiti-lo. Decidido sem ver resultados desta suite |

## Regras e consequências

- **A v3 foi decidida depois de ver resultados do piloto.** Aplica-se igualmente aos dois braços. Os registos antigos voltam a ser avaliados a partir da saída guardada (`report.py`), sem gerar de novo.
- **Regra de decisão do router:** não foi alterada. Continua a de e56982a.
- **Held-out:** ainda não tinha resultados quando a v3 foi fixada.
- **Erro de transporte do piloto:** um registo com erro (HumanEval-147, braço pro, timeout) tinha ficado no ficheiro de resultados. Foi movido para `direct-pro.errors.jsonl` para ser repetido, e não contado como resposta errada.

## Truncamento nas suites de escolha múltipla (verificado, sem alteração)

- **Calibração até ao momento:**
  - braço pro: 14 de 40 respostas MC cortadas aos 16 tokens;
  - braço fast: 1 de 120.
- **Formato:** em 13 das 14 a resposta começa pela letra e repete o texto da opção. Só 1 (`'A. 46,295  \nB.'`) parece uma lista de opções, e foi extraída como "A".
- **Decisão:** é um caso isolado, por isso o limite de 16 tokens fica. Se o held-out mostrar mais casos destes, a questão volta a ser aberta.

## Regras de completude (antes de `build_route_table`)

- **Contagens:** 360 registos por braço na calibração e 360 no held-out.
- **Erros:** ficheiros `*.errors.jsonl` sem itens pendentes.
- **Código:** nenhum registo com `detail.status == "timeout"`. Se houver, executar de novo com a CPU livre.
- **Item que nunca termina:** repete-se uma vez com a CPU livre. Se voltar a falhar, conta como errado para esse braço e não é descartado. Descartá-lo favoreceria o modelo mais lento.
- **Latências:** os itens do piloto foram medidos com a CPU carregada (um levou 207 s). As medianas de latência excluem-nos ou indicam isso explicitamente.
- **Congelamento:** o protocolo fica congelado em general-v4 antes do held-out.
