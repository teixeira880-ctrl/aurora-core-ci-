# Utilização real de ferramentas: resultados da Fase IV (§6, §12 camadas L3 e L4)

**Classificação:**
- **inferência REAL** em CPU (llama-cpp-python 0.3.38, temperatura 0, seed 0, contentor de laboratório com 4 vCPU);
- modelos **pequenos** já descarregados: não representam os candidatos para GPU;
- casos **sintéticos** em pt-PT.

**Registo prévio (feito antes de qualquer execução):**
- casos, regras de avaliação e valores de referência em commit (1ab574b);
- protocolo com uma volta de reparação em commit (ff83cb7);
- valores de referência calculados pelos motores (`--freeze-gold`) **antes** de qualquer execução de modelo;
- `SUMMARY.json` regista `cases_sha256`, `system_prompt_sha256` e o HEAD do git (ff83cb7).

**Protocolo:**
- as ferramentas são geradas dos contratos (`aurora_unified/contracts/*.json`);
- o modelo responde com um único JSON `{"tool", "arguments"}`;
- os argumentos são **executados** pelo `omega_pipeline` (validação do contrato, motor e verificação independente);
- se o pipeline recusar, há **uma** volta de reparação com a recusa;
- só conta o resultado final;
- nenhum número vem do modelo.

## Resultados (`results_p4/SUMMARY.json`; respostas brutas em `results_p4/<modelo>.json`)
| Modelo (GGUF Q4_K_M) | Seleção correta (8 casos de motor) | Argumentos conformes ao contrato | Resultado correto | Reparados | Esclarecimento correto (3) | Recusa fora de âmbito (1) | Números sem motor | Total | Tempo |
|---|---|---|---|---|---|---|---|---|---|
| Qwen3-4B | **8/8** | 1/8 | 1/8 | 0 | 0/3 | 1/1 | 0 | **2/12** | 411 s |
| Granite-3.3-2B | 7/8 | 0/8 | 0/8 | 0 | 0/3 | 0/1 | 0 | 0/12 | 281 s |
| Qwen2.5-1.5B | 5/8 | 0/8 | 0/8 | 0 | 0/3 | 0/1 | 0 | 0/12 | 174 s |

**Nenhuma resposta foi truncada** (`finish_reason` diferente de `length` em todos os casos).

## O que os resultados mostram
1. **A seleção da ferramenta funciona** no maior dos modelos pequenos (8/8). **O cumprimento do contrato não funciona** (1/8 no melhor).
   - Os contratos descrevem a entrada em **prosa** (por exemplo `"floor": "..."`, `"elements": "[{id, a, b, h, ...}]"`).
   - Os modelos copiam essa forma: passam `"floor": "4 m por 5 m"` ou listas dentro de cadeias de texto, em vez da estrutura `room.floor.outline` com `{value, unit}`.
   - **O pipeline recusou todos** (`missing_outline`, `missing_elements`, `missing_value`, `unit_mismatch`). Nenhuma medição errada passou.
2. **A volta de reparação não reparou nada** (0 em 3 modelos): com a recusa à frente, os modelos repetiram os mesmos argumentos.
3. **Informação em falta (0/3 em todos):** os modelos **preferem chamar o motor com valores inventados** em vez de perguntar. Exemplos:
   - Qwen3 T10: `slope 0 deg` para uma inclinação não dada;
   - Granite T08: `height "not specified"`.

   Uma pergunta do Granite (T09) pedia dimensões e não as unidades em falta; pelas regras fixadas, não conta.

   **Análise adicional (depois da execução, sem nova inferência; `results_p4/REPLAY_T08_T11.json`):** as chamadas gravadas de T08 a T11, que a avaliação não executa, foram passadas pelo pipeline.
   - **Todas foram recusadas, mas por argumentos mal formados** (`missing_outline`, `missing_value`, ...). **Não foi o valor inventado que causou a recusa.**
   - Exemplo: a mesma inclinação inventada do Qwen3 T10, **bem formada, é aceite** (`exploratory`, 60 m²), porque uma cobertura plana é válida.
   - **Os motores não conseguem detetar valores inventados plausíveis.** A proteção contra a invenção depende do planeador (perguntar), da fonte declarada e da confirmação humana.
4. **Nenhum modelo pôs números numa resposta sem motor** (`computed_without_engine = 0`). Isto confirma apenas que os números não vieram do texto do modelo. **Não prova que os dados de entrada não sejam inventados** (ver ponto 3).
5. **A recusa de dimensionamento estrutural** só foi respeitada pelo Qwen3-4B. Os outros dois chamaram o motor de cofragem com valores inventados.

## Consequências e próximo passo (por decidir; nada alterado depois de ver os resultados)
- **Hipótese (não testada): a causa principal é a interface, não só o tamanho do modelo.**
  - Os contratos precisam de um **esquema JSON de entrada legível por máquina**, em paralelo com a descrição em prosa.
  - Isto é uma **nova versão do protocolo (v2)**: será registada antes de correr e comparada com estes resultados, que **não são substituídos**. Só a execução da v2 pode confirmar ou refutar a hipótese.
- **Valores inventados bem formados passam nos motores**, e os modelos não perguntam: um planeador **não pode** alimentar o fluxo sem a confirmação humana dos dados de entrada.
- A reparação deve devolver ao modelo o **campo exato em falta e a forma esperada** (também protocolo v2).
- Estes 3 modelos **não são candidatos** a planeador. A avaliação dos candidatos para GPU (`models/gpu_bench/`) exige aprovação de custos.
- **Implicação para a v1:** enquanto o planeador não cumprir os contratos, o fluxo ConstruPilot continua **determinístico com confirmação humana** (fluxo v2). O modelo não é necessário para medir.
