# Arquitetura de concorrência — Etapa B

**Estado:** implementada no ramo `engineering/project-absolute-phase2`. Sem merge, sem deploy e sem alterações no Acer. As medições usam um modelo **simulado**: medem a arquitetura de admissão, não o desempenho de modelos ou de GPU.

## 1. Porque o cálculo esperava pela inferência (F04)

O problema foi investigado antes de mudar código. Uma chamada direta ao Core mostrou que **as duas camadas serializavam**, e por isso corrigir só uma não resolvia o F04.

| # | Ponto de serialização | Ficheiro | Efeito medido antes |
|---|---|---|---|
| S1 | Guardian do Core: **um único slot** (`MAX_ACTIVE=1`) para todo o `/v1/*`, incluindo `/v1/compute/*` | `server/v888_guardian.py` (antes: `SCHED`, um só `Scheduler`) | Cálculo direto ao Core durante 2 chats lentos: **14–19 s**, todos em fila no Guardian (`x-aurora-queue-ms` 19 020) |
| S2 | Gateway: `lane.heavy` (2 ativos + 6 em fila) partilhada por chat, embeddings **e cálculo** | `aurora_unified/app.py` (`_calc`), `orchestrator.py` (`s_concrete`), `lane.py` | Só cálculos com 25/50/100 clientes: **91/96/98 % de 503**, embora cada cálculo dure ~3 ms |
| S3 | Worker: **um** `threading.Lock` para todos os trabalhos (visão, PDF, OCR, tabela, ciência, plantas, memória), mais `lane.worker` com 1 vaga | `aurora_unified/worker.py`, `lane.py` | Durante uma visão de 15 s, `table.analyze` e `pdf.read` diretos levavam **503**, e `memory` pelo gateway esperava **13,7 s** |
| S4 | Orçamento de tarefas abertas por cliente (4) partilhado entre chat e cálculo | `aurora_unified/tasks.py` | Com 4 chats lentos abertos, um cálculo submetido como tarefa recebia **429** |
| — | `capacity = asyncio.Semaphore(1)` (chat e embeddings) e `core_lab.LOCK` | `server/main.py:50`, `server/core_lab.py:79` | Protegem o servidor de modelos. **Não foram alterados** |

### Porque existia o limite de um slot

A razão **não está documentada** no repositório. Os comentários do próprio Guardian tratam o slot como capacidade de inferência:
- *«Status and lease release consume no inference capacity»*;
- *«a slow client can no longer hold inference capacity»*;
- a docstring do lease: *«so they share the same single slot»*.

A **inferência** que tiro daqui é esta: o slot protege um único servidor de modelos local, a GPU, e a sua memória. Esta é uma hipótese; o repositório não declara a VRAM disponível. A aplicação ao cálculo determinístico aparece como **efeito lateral** de o envelope cobrir todo o `/v1/*`. Por isso a capacidade de inferência **manteve-se** em 1 e só se separou o que não usa o modelo. O `Semaphore(1)` não foi aumentado.

## 2. Arquitetura depois da Etapa B

```
cliente ─> Gateway (Unified, 1 processo, 1 event loop)
             ├─ lane.heavy  (2 + 6)  chat, embeddings, passos LLM do orquestrador ─┐
             ├─ lane.calc   (8 + 56) /v1/calculations, passo de cálculo do orquestrador ─┤
             ├─ lane.worker (1 + 4)  trabalhos CPU do worker (PDF, OCR, tabela, ciência, plantas, memória) ─> Worker classe cpu (1)
             └─ lane.worker_gpu (1 + 4) visão ─> lease de inferência no Core + Worker classe gpu (1)
                                                                                     │
           Core (1 processo, 1 event loop) ── Guardian: mesmo envelope para todas as classes
             ├─ classe inference  (1 ativo, fila 6, 3/principal, 30 s, 200 s)  ── servidor de modelos (Ollama local)
             └─ classe compute    (8 ativos, fila 64, 32/principal, 10 s, 30 s) ── motores determinísticos
```

### Decisões principais

- **Classes de admissão e não microserviços.** O Guardian tem um `Scheduler` por classe: fila justa, envelhecimento, limites, prazo e leitores. O envelope é **idêntico** para todas: limite de corpo e de resposta, verificação JSON, prazo, cancelamento ao desligar e cabeçalhos de pedido. Não foi criado nenhum processo novo.
- **Classificação por lista explícita, nunca por cabeçalho.** `ROUTE_CLASS` tem só `POST /v1/compute/concrete-volume`. Qualquer outra rota, incluindo as desconhecidas, futuras ou parecidas (`/v1/compute/x`, `/v1/compute/concrete-volume/`), fica em `inference`, o valor conservador por omissão. Um handler só entra em `compute` depois de ler o código e confirmar que nunca chama um servidor de modelos. Exemplo: `lab_v6.py` tem uma rota de cálculo e outra que chama o Ollama.
- **Leases só na inferência.** Um lease pedido fora da classe `inference` é recusado.
- **Limites encadeados.** A lane de cálculo do gateway (8 + 56 = 64) cabe dentro da classe `compute` do Core (8 + 64 = 72; leitores 80). Assim o Core nunca recusa primeiro. Há um teste que garante isto.
- **Worker: uma vaga por classe.** A classe `gpu` (`vision.observe`) é separada da `cpu`, que inclui as operações em processo (`research.search`, `memory`), cuja segurança entre threads não está verificada. Desde o F18, `science.eval` corre num processo filho com prazo. A concorrência CPU **continua a 1**, porque a memória dos processos filhos (OCR/PDF) não foi medida.
- **Compatibilidade.**
  - Todos os campos novos são aditivos: `classes`, `routes_by_class`, `timing`, `compute_resources` e `lanes` no estado; `capabilities` no `/ready`; `x-aurora-workload-class`, `x-aurora-queue-ms` e `x-aurora-exec-ms` nas respostas do Core; `X-Aurora-Busy-Layer` nos 503; `by_class` no estado do worker.
  - As chaves antigas do `/v1/guardian/status` (`active`, `max_active`, `scheduler`…) continuam a descrever a inferência.
  - O 503 continua a ser `server_overloaded`, com `Retry-After`.

## 3. Gestão de recursos (pedido §8): o que foi feito e o que não foi

| Mecanismo | Estado | Onde |
|---|---|---|
| Filas independentes | **Feito** | Classes do Guardian; lanes `heavy`/`calc`/`worker`/`worker_gpu`; locks do worker por classe; orçamentos de tarefas por classe |
| Limites de concorrência configuráveis | **Feito** | `AURORA_GUARDIAN_COMPUTE_*`, `AUA_CALC_INFLIGHT/QUEUE/WAIT`; os existentes mantêm-se |
| Backpressure | **Feito** | Filas limitadas; 503 imediato com `Retry-After` e a camada que recusou (`X-Aurora-Busy-Layer`) |
| Prioridades e justiça | **Mantido** | Fila justa por principal com envelhecimento, agora **por classe** |
| Timeouts | **Feito por classe** | Espera em fila e prazo de processamento próprios da classe `compute` (10 s / 30 s) |
| Cancelamento | **Mantido e verificado** | Cancelamento ao desligar em todas as classes; teste `cancel` (contador +1, slot libertado) |
| Proteção contra saturação | **Feito** | `max_readers` por classe (era global e acoplava as classes) |
| Retries controlados | **Não implementado (decisão)** | O servidor não repete pedidos. O cliente recebe `Retry-After`. Repetir inferência no servidor duplicaria carga na GPU |
| Idempotência | **Não alterado** | Cálculo: puro e determinístico, sem efeitos laterais. Tarefas: identificador do servidor. Chaves de idempotência fornecidas pelo cliente ficam para a Etapa C, se houver necessidade |
| Circuit breaker | **Diferido com critério** | Com o modelo pendurado, os cálculos não são afetados (0 % de erros). A inferência em fila falha em 20–30 s e o pedido em serviço até ~95 s, ou seja, nada fica pendente indefinidamente. Só se justifica com um backend real e um sinal de saúde fiável (ver BENCHMARK_RESULTS §6) |
| Recuperação de workers | **Mantido** | Supervisor (`auto_recover`) e morte da árvore de processos no worker |
| Controlo de memória | **Parcial** | Limites de corpo e resposta mantidos. CPU do worker a 1 até medir a RSS dos processos filhos |
| Workers especializados | **Feito no nível mínimo** | Classes `cpu`/`gpu` no worker existente; sem novos serviços |

## 4. Limite conhecido: isolamento de admissão, não de execução

O Core e o gateway são **um processo e um event loop cada**. As classes garantem que o cálculo **não espera numa fila** atrás da inferência. Não garantem que um handler que bloqueie o loop deixe de atrasar os outros. Foi verificado o seguinte:
- **Handlers v82–v88.** São `def` síncronos, que o FastAPI corre num threadpool, por isso não bloqueiam o loop.
- **`core_lab /ask` com `use_demo_rag`.** Faz numpy dentro de `async def`. O índice de demonstração é pequeno e isto não foi medido; fica como risco residual.
- **Teto de débito do cálculo.** A sobreposição efetiva medida no Core foi de 1–2 execuções, não 8, porque `concrete_volume` corre no loop. O teto é de **~350–440 cálculos/s** neste contentor (4 CPUs), com a stack já a ~1 núcleo.
- **Contrato para motores pesados futuros** (geometria, IFC/DWG, orçamentos grandes). Correm **fora do loop**: num processo filho do worker (classe `cpu`) ou num executor. Só entram na classe `compute` do Core se forem curtos e puros (ver WORKLOAD_ISOLATION §3).

## 5. Configuração

| Variável | Omissão | Efeito |
|---|---|---|
| `AURORA_GUARDIAN_MAX_ACTIVE` | 1 | Inferência em simultâneo, inalterado |
| `AURORA_GUARDIAN_COMPUTE_MAX_ACTIVE` | 8 | Cálculos em execução no Core |
| `AURORA_GUARDIAN_COMPUTE_MAX_QUEUE` / `_MAX_QUEUE_PER` | 64 / 32 | Fila da classe `compute`, total e por principal |
| `AURORA_GUARDIAN_COMPUTE_QUEUE_WAIT` / `_MAX_PROCESSING` | 10 s / 30 s | Prazos da classe `compute` |
| `AUA_CALC_INFLIGHT` / `AUA_CALC_QUEUE` / `AUA_CALC_WAIT` | 8 / 56 / 10 s | Lane de cálculo do gateway (manter ≤ classe `compute`) |
| `AURORA_COMPUTE_BACKENDS` | vazio | Contrato de recursos (COMPUTE_EXPANSION_PLAN); só é reportado no estado |

Nenhuma destas variáveis foi aplicada no Acer. As omissões reproduzem o comportamento do código sem configuração.
