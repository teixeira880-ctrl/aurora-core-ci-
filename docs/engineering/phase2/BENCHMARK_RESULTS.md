# Resultados de benchmark — Etapa B

> **Modelo SIMULADO.** Todos os tempos de modelo vêm de `stub_ollama_v2_SIMULATED.py`, que tem um atraso fixo (`STUB_DELAY`, `STUB_VISION_DELAY`). Estes números medem a **arquitetura de admissão e isolamento**. Não medem desempenho de modelos nem de GPU, e não foram obtidos no Acer. Não houve inferência real.

## 1. Método

| Item | Valor |
|---|---|
| «Antes» | commit `7c3a22d` (ferramenta e metas já corrigidas, sem nenhuma alteração de arquitetura) |
| «Depois» | commit `185b779`, árvore limpa (`after dirty: False`). O F18 (`6ceff8a`) só toca no worker e é medido à parte (§7) |
| Máquina | Contentor de 4 CPUs, stack completa em loopback (Core, gateway, worker, stub) via `tools/integration_stack.py` |
| Ferramenta | `tools/bench_concurrency.py` |
| Metas | `BENCHMARK_TARGETS.md` (T1–T10), registadas em `7c3a22d` **antes** da medição «depois» e não ajustadas |
| Evidência | `evidence/stage_b/before/`, `evidence/stage_b/after_final/`, comparação em `evidence/stage_b/compare_before_after_final.txt` |

A ferramenta faz o seguinte:
- **Sondas de cálculo em carga aberta** (10/s), para que um pedido lento não esconda os seguintes.
- **Ciclos fechados de duração fixa** para débito.
- **Entradas distintas por pedido**, com verificação do resultado. Isto deteta respostas erradas ou trocadas entre clientes.
- **Atribuição de cada 503** ao código e à camada que recusou (`X-Aurora-Busy-Layer`).
- **Concorrência efetiva**, por duas vias:
  - a sobreposição dos intervalos de execução que o Core regista (`/v1/guardian/status?intervals=1`, anel com os últimos 1024 pedidos, por isso é uma amostra do fim de cada fase);
  - o `max_inflight` que o próprio stub reporta (é a concorrência **de inferência**).

**Concorrência de pedidos vs. concorrência de inferência.** Os «clientes» são pedidos HTTP em simultâneo. A inferência em simultâneo é o que chega ao servidor de modelos (`sim max_inflight`). Em todas as fases foi 1, antes e depois, por desenho.

## 2. Cenário original do F04: cálculo durante 2 chats lentos de 15 s (T1)

| Caminho | Antes (3 repetições) | Depois (3 repetições) |
|---|---|---|
| Cálculo pelo gateway | 29 053 / 29 023 / 29 023 ms | 7,5 / 4,0 / 6,0 ms |
| Cálculo direto ao Core | 14 012 / 14 016 / 14 013 ms | 1,8 / 8,1 / 2,5 ms |

T1 (< 100 ms): **cumprida**.

## 3. Cargas de 1 a 100 clientes

### 3.1 Só cálculos, ciclo fechado e sem pausa (T3)

| Clientes | Antes: erros / p95 / ok/s | Depois: erros / p95 / ok/s | Camada que recusou (depois) |
|---|---|---|---|
| 1 | 0 % / 3,2 ms / 360 | 0 % / 3,1 ms / 358 | — |
| 5 | 0 % / 15 ms / 442 | 0 % / 13 ms / 440 | — |
| 10 | **35 %** / 37 ms / 303 | 0 % / 39 ms / 392 | — |
| 25 | **91 %** / 195 ms / 55 | 0 % / 93 ms / 356 | — |
| 50 | **96 %** / 505 ms / 22 | 0 % / 196 ms / 314 | — |
| 100 | **98 %** / 1,12 s / 10 | **90 %** / 1,73 s / 55 | só `gateway-lane:calc` |

- **Antes**, todos os 503 vinham de `gateway-lane:heavy`, a fila **da inferência**.
- **Depois**, até 50 clientes não há 503. Acima da capacidade declarada da lane (8 + 56 = 64), os 503 vêm só da camada de cálculo.
- T3: **cumprida** tal como foi escrita.

**Resultado desfavorável, sem esconder.** A 100 clientes que repetem logo a seguir a um 503, sem respeitar o `Retry-After`, o débito útil cai para 55/s e o p95 sobe para 1,73 s. A causa provável é esta: as recusas em tempestade consomem o mesmo event loop que serve os cálculos. Com clientes que respeitam a pausa (cenário `calcbackoff`):

| Clientes | Erros | p95 | p99 | ok/s |
|---|---|---|---|---|
| 64 (= capacidade) | 0 % | 176 ms | 194 ms | 410 |
| 100 | 17 % (só `gateway-lane:calc`) | 246 ms | 257 ms | 310 |

O teto de débito do cálculo é de **~350–440/s** neste contentor. A sobreposição efetiva no Core foi de 1–2 execuções, não 8, porque `concrete_volume` corre no event loop (CONCURRENCY_ARCHITECTURE §4).

### 3.2 Só chats (T5)

| Clientes | Antes: erros / ok/s | Depois: erros / ok/s | Inferência em simultâneo |
|---|---|---|---|
| 1 | 0 % / 0,5 | 0 % / 0,5 | 1 |
| 5 | 0 % / 0,5 | 0 % / 0,5 | 1 |
| 10 | 82,5 % / 0,5 | 82,5 % / 0,5 | 1 |
| 25 | 97,6 % / 0,5 | 97,6 % / 0,5 | 1 |
| 50 | 99,0 % / 0,5 | 99,0 % / 0,5 | 1 |
| 100 | 99,5 % / 0,5 | 99,5 % / 0,5 | 1 |

O comportamento da inferência ficou **igual**, de propósito: um pedido de cada vez (2 s no stub), com o resto recusado com 503 e `Retry-After` pela `lane.heavy`. T5: **cumprida**. O débito de 0,5/s é o do stub e **não é uma capacidade de GPU**.

### 3.3 Misto: sondas de cálculo a 10/s durante N chats (T2)

| Chats | Antes: erros / p95 das sondas | Depois: erros / p50 / p95 / p99 |
|---|---|---|
| 1 | 65 % / 1,98 s | 0 % / 8,6 / 10,3 / 19,8 ms |
| 5 | 94 % / 10,1 s | 0 % / 8,4 / 9,5 / 13,9 ms |
| 10 | 97 % / 14,0 s | 0 % / 8,0 / 9,2 / 12,3 ms |
| 25 | 98 % / 14,0 s | 0 % / 8,2 / 9,9 / 14,1 ms |
| 50 | 98 % / 14,0 s | 0 % / 9,1 / 13,5 / 59,2 ms |
| 100 | 98 % / 14,0 s | 0 % / 9,3 / 24,9 / **99,9 ms** |

T2 (0 % de erros e p95 < 100 ms): **cumprida**. O p99 a 100 chats fica no limite (99,9 ms). É o custo de servir as recusas de inferência no mesmo processo.

### 3.4 CPU e memória

| Medida | Antes | Depois |
|---|---|---|
| CPU média da stack, cálculo com 1 / 50 / 100 clientes | 102 / 104 / 99 % | 101 / 121 / 102 % |
| RSS da stack, intervalo em todas as fases | 178–207 MB | 193–215 MB |

A RSS **sobe ao longo das fases nas duas corridas** (178 → 207 MB antes; 193 → 215 MB depois), e o «depois» começa ~15 MB acima. A atribuição às amostras e anéis de tempos acrescentados (`Lane`, `TIMING`, ambos com tamanho limitado) é uma **hipótese não medida**. Não foi feito nenhum teste de fuga de memória de longa duração.

## 4. Falhas do modelo

| Cenário | Antes | Depois | Meta |
|---|---|---|---|
| **Modelo pendurado** (SIGSTOP ao stub): sondas de cálculo | **100 % de erros** | 0 % de erros, p95 11,6 ms | T8 cumprida |
| Modelo pendurado: chat em fila | 503 | 503 `server_overloaded` aos 30,0 s (prazo de fila) | Nada fica pendente |
| Modelo pendurado: chat em serviço | — | 200 aos 41 s, depois de retomar. Máximo teórico ~95 s (timeout do gateway) | Nada fica pendente |
| Modelo pendurado: texto livre no orquestrador | — | 503 aos 20,0 s, sem resultado inventado | — |
| Recuperação depois de retomar | — | chat 200 em 2,02 s; inferência ativa/em espera = 0/0 | Previsível |
| **Modelo em baixo** (SIGKILL ao stub): sondas de cálculo | 0 % de erros, p95 3,6 ms | 0 % de erros, p95 7,5 ms | T9 cumprida |
| Modelo em baixo: chat | 502 em 11 ms | 502 `bad_gateway` em 18 ms | Falha depressa |
| `/ready` com o modelo em falha | 503 sem detalhe | 503 com `capabilities: {calculations: true, inference: false}` | Aditivo |

## 5. Isolamento inverso e documentos

**Durante 100 clientes de cálculo em saturação:**

| Medida | Resultado |
|---|---|
| Chamada de administração `GET /admin/api/keys` (n=50) | 0 % de erros, p95 8,7 ms |
| `/ready` (n=26) | 0 % de erros, p95 259 ms, **p99 1,03 s** (desfavorável: partilha o loop do gateway) |
| Chat (n=2) | 200 em 10,15 s (inclui espera na `lane.heavy`) |

**Permissões durante a carga.** 134 pedidos sem âmbito foram feitos (67 de cálculo, 67 de chat). Todos receberam 403 e nenhum recebeu 200: **0 fugas**.

**Worker durante uma visão de 15 s (classe `gpu`):**

| Medida | Antes | Depois |
|---|---|---|
| `table.analyze` direto | 503 | 200 em 71 ms |
| `pdf.read` direto | 503 | 200 em 185 ms |
| `memory` pelo gateway | 13,7 s | 6 ms |
| Admin no Core (n=1 por corrida) | 4 ms | 43 ms (4 ms na corrida `after_slice2`) |

**Tarefas.** Com 4 tarefas de chat lentas abertas pelo mesmo cliente, um cálculo submetido como tarefa recebia **429** antes. Depois, completa em 59 ms com o resultado certo.

**Cancelamento (T7).** O comportamento foi igual antes e depois:
- o contador `cancelled` subiu 1;
- `active` voltou a 0;
- o cálculo seguinte respondeu em 10,7 ms e o chat seguinte em 2,02 s.

## 6. Disjuntor (circuit breaker): porque ficou diferido

Com o modelo pendurado, o isolamento já dá:
- cálculos sem erros;
- inferência em fila recusada aos 30 s;
- texto livre recusado aos 20 s.

Um disjuntor só encurtaria a espera **da inferência**, e precisa de um sinal de saúde fiável que hoje não existe. O stub não serve para afinar limiares. Decisão D-B5: fica para quando houver um backend real e uma sonda de saúde por backend (COMPUTE_EXPANSION_PLAN §3).

## 7. F18: expoente sem limite no worker

| Medida | Antes | Depois |
|---|---|---|
| `Fraction('1e10000000')`, como fazia `frac()` | 8,0 s de CPU | — |
| `worker.frac('1e10000000')` | — | recusado em 0,02 ms |
| `science.eval` com esse valor, worker real | corria no processo do worker, sem prazo | 422 em < 2 s, num processo filho com prazo |

Evidência: `evidence/stage_b/f18/`.

A primeira versão (`6ceff8a`) podia ser contornada com sublinhados no expoente: `'1e1_0000000'` custava 6,8 s. O problema foi encontrado pelo Advisor e corrigido em `21be9c4` com uma gramática numérica estrita. Agora é recusado em 0,01 ms. A meta do roteiro era «400 em < 50 ms». O worker devolve **422**, o código que já usa para entradas inválidas. A recusa demora < 50 ms. O pedido completo, com o arranque do processo filho, demora mais.

## 8. O que estes números não dizem

- Nada sobre GPUs, VRAM, tokens/s ou latência de modelos reais.
- Nada sobre o Acer. Não foi tocado.
- Os p99 com poucas amostras (chat n=2, `/ready` n=26) são indicativos.
- A janela de execução do Core (1024 pedidos) só cobre o fim de cada fase de carga.
