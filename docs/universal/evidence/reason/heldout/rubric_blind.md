# Erros de formulação no held-out (rubrica `FORMULATION_RUBRIC.md`)

**Método da codificação:**
- Feita **às cegas** por um subagente novo, que recebeu só a rubrica e 61 casos baralhados (enunciado, oráculo e resposta), sem rótulo de braço.
- Os casos são todas as respostas avaliadas como erradas nos braços plain, agente, motor e motor + motores especializados.
- O desbloqueio foi feito depois, com `key.json`. O resultado está em `rubric_codes_unblinded.json`.
- É uma codificação única, sem segundo codificador nem medição de concordância. **É descritiva.**

**Código principal por braço** (o motor e o motor + motores especializados aparecem sozinhos, sem política):

| Braço | n errados | A1 cálculo | F1 leitura | F2 grandeza | F3 omissão | F5 relação/fórmula | F6 unidades | F7 dados inventados | O1 formato |
|---|---|---|---|---|---|---|---|---|---|
| plain | 11 | 5 | 0 | 0 | 2 | 1 | 0 | 3 | 0 |
| agente | 35 | 0 | 1 | 3 | 2 | 11 | 3 | 8 | 7 |
| motor | 9 | 0 | 0 | 0 | 1 | 3 | 2 | 3 | 0 |
| motor + motores especializados | 6 | 0 | 0 | 0 | 0 | 2 | 1 | 3 | 0 |

**Leitura (descritiva):**
- **Plain:** quase metade dos erros (5 de 11) são de cálculo com uma formulação correta. É o tipo de erro que o cálculo determinístico elimina.
- **Motor:** não tem erros de cálculo; os que sobram são de formulação.
- **Agente:** domina o F5 (relação errada) e o F7. O F7 inclui responder aos 8 itens sem resposta.
