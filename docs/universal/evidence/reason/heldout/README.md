# reason-v1.2: held-out (2026-12-09), uma só passagem

**Classe da evidência:** inferência real. Pesos reais (Qwen3-4B Q4_K_M, sha256 7485fe6f…) correram em CPU, num contentor de 4 vCPU, através do adaptador de desenvolvimento llama-cpp. Não é o runtime de produção nem o Acer.

**Integridade da corrida:**
- Os hashes da fase 2 (`ops/bench/reason/FROZEN_stage2_sha256.txt`) foram verificados depois da corrida: 0 diferenças.
- Não houve erros de transporte e nenhum item foi repetido.

**Itens:**
- 48 do held-out quantitativo: matemática, engenharia, finanças e interpretação, 12 de cada, dos quais 8 sem resposta. Foram escritos por um subagente que só recebeu a especificação. O executor não os leu antes da corrida.
- 16 da fatia pública gsm8k (MIT).
- As faixas de lógica e de programação (24 itens) e os 8 itens mbpp **não foram corridos**: as faixas não estão congeladas.

## Teste primário pré-registado: REJEITADO

Comparação: braço `engine` com a política `tiered_verify` (fixada na calibração, emenda B3′), contra o `plain`. n = 64.

| Condição | Resultado | Regra | Cumprida? |
|---|---|---|---|
| Menos respostas erradas entregues | 5 contra 11. Pares discordantes 6–0; McNemar exato unilateral p = 0,0156 | p < 0,05 | sim |
| Corretas perdidas (emparelhado: o plain acerta, o motor não) | 9 | ≤ ⌈0,05·64⌉ = 4 | **não** |

**Veredicto:** rejeitado. **Nada é ativado.**

A redução de respostas erradas é real nesta amostra. A hipótese pré-registada era "as respostas erradas passam a abstenções", e confirma-se em parte. Mas a verificação também transforma em abstenções 9 respostas certas, e a perda excede a margem pré-registada.

### Resultados por braço (n = 64, intervalos de Wilson a 95 %)

| Braço | Corretas | Abstenções | Erradas | IC das erradas | Sem linha `RESPOSTA:` | Latência p50/p90 (s) | CPU do adaptador/item (s) | RSS de pico do adaptador / runner (MB) |
|---|---|---|---|---|---|---|---|---|
| plain | 53 | 0 | 11 | 0,10–0,28 | 0 | 36 / 56 | 143 | 4846 / 27 |
| agente (prompt B1; regra pré-registada: estado sem resposta = errado) | 29 | 0 | 35 | 0,43–0,66 | 8 | 16 / 27 | 71 | 5029 / 43 |
| agente, leitura descritiva `agent_product` (sem resposta → plain) | 36 | 0 | 28 | 0,32–0,56 | 0 | — | — | — |
| motor sozinho (iteração 2) | 17 | 38 | 9 | 0,08–0,25 | 0 | 34 / 55 | 136 | 5045 / 28 |
| **motor + `tiered_verify`** (política primária) | 45 | 14 | **5** | 0,03–0,17 | 0 | **71 / 112** (plain + motor) | 279 | — |
| motor + motores especializados, `tiered_verify` (descritivo) | 41 | 17 | 6 | 0,04–0,19 | 0 | — | — | — |

Para o motor + motores especializados com `tiered_verify`, os pares discordantes ficaram 5–0 (p = 0,031), com 13 corretas perdidas. Fica **inconclusivo** pela regra A6: há menos de 6 pares discordantes.

**Custo:** a política primária soma as chamadas do plain e do motor. Isso dá cerca de o dobro da latência e do CPU por pergunta. Tokens de completion: 32 056, contra 17 960 do plain. A contagem de tokens do braço do agente não foi registada: o registo guarda só `total_tokens`.

### Por subgrupo (política primária contra plain)

| Subgrupo | n | Erradas do plain | Erradas da política | Ganhos | Perdas |
|---|---|---|---|---|---|
| Held-out respondível | 40 | 7 | 2 | 5 | 7 |
| Held-out sem resposta | 8 | 3 | 2 | 1 | 0 |
| gsm8k | 16 | 1 | 1 | 0 | 2 |

### Por que o motor sozinho se absteve tanto

O motor sozinho absteve-se em 42 de 64 itens por falha de verificação. Na calibração tinham sido 12 de 24. Falhas por verificação: `units` 35, `asked` 9, `used` 6, `eval` 4, `grounded` 4, `parse` 3, `constants` 3, `sign` 1.

O verificador de unidades depende das anotações que o modelo de 4B escreve, e essas anotações são ruidosas. Num conjunto novo, a taxa de falsos positivos subiu muito. Já se tinha visto isto na calibração: as falhas só "moles" estavam certas em 4 de 7 casos. Mas o salto não era previsível a partir da calibração.

## Alucinação (definição operacional)

| Braço | Itens sem resposta respondidos (de 8) |
|---|---|
| plain | 3 |
| agente | **8** (o agente nunca se absteve) |
| motor sozinho | 3 |
| política primária | 2 |

- **Dados ou constantes que não estão no enunciado:** só são mensuráveis nos braços do motor, em que são bloqueados antes da entrega.
  - motor: 4 dados não fundamentados e 2 constantes fora da lista;
  - motor + motores especializados: 3 dados não fundamentados e 3 constantes fora da lista.
  - Nos braços plain e agente **não foi medido**: não há uma formulação estruturada para verificar.
- **"Resposta diferente do resultado da ferramenta":** é 0 por construção no motor, porque o valor é sempre o calculado. No agente não foi medido.

## Erros de formulação (rubrica)

Ver `rubric_blind.md`. A codificação foi feita às cegas por um subagente novo, sem rótulos de braço. No plain, 5 dos 11 erros são de cálculo com a formulação correta (A1). O motor não tem erros A1, e os seus 9 erros são de formulação (F3, F5, F6, F7).

## Limitações

- Um só modelo (4B) e um só runtime (CPU). Não há repetições.
- Um único autor escreveu o held-out, e não houve validação humana dos itens.
- n = 64. Efeitos de 3–4 itens não são detetáveis.
- O desenho da política foi ajustado na calibração e no probe: 3 iterações e 3 alterações de política, todas antes do held-out e registadas no `PROTOCOL.md`.
- A comparação com o agente é descritiva. O protocolo do agente foi alterado na calibração (B1).
- O parsing inglês de milhares está inativo, como declarado no protocolo.
