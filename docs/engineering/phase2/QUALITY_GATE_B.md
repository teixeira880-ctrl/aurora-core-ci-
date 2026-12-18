# Quality Gate B — Concorrência e isolamento de cargas

**Ramo:** `engineering/project-absolute-phase2`. Sem merge, sem deploy e sem alterações ao `main` ou ao Acer. Não foi usada nem contratada infraestrutura paga.
**Modelo:** todas as medições usam um modelo **SIMULADO**. Provam a arquitetura de admissão e isolamento, não o desempenho de inferência ou de GPU.
**Estado pedido:** aprovação do Gate B. A Etapa C **não** foi iniciada.

## 1. Resumo

| Pergunta | Resposta | Evidência |
|---|---|---|
| Um chat lento ainda bloqueia cálculos? | Não. No cenário original do F04, 29 053 ms → 4–7,5 ms | BENCHMARK_RESULTS §2 |
| Porque bloqueava? | Quatro pontos de serialização: S1 Guardian com um slot, S2 `lane.heavy` partilhada, S3 lock global do worker, S4 orçamento de tarefas partilhado | CONCURRENCY_ARCHITECTURE §1 |
| O `Semaphore(1)` foi aumentado? | **Não.** A inferência continua a 1. Só se separou o que não usa o modelo | CONCURRENCY_ARCHITECTURE §1 |
| Microserviços novos? | Nenhum. São classes de admissão nos processos existentes | DECISIONS D-B1 |
| Multi-GPU | Só contrato e validação (VRAM nunca somada). Não está ligado ao caminho dos pedidos | COMPUTE_EXPANSION_PLAN |
| Contratos existentes | Mantidos. Todos os campos novos são aditivos | CONCURRENCY_ARCHITECTURE §2 |

## 2. Alterações (commits, por ordem)

| Commit | Conteúdo |
|---|---|
| `d470d13` | Instrumentação (tempo em fila e de execução), só observabilidade |
| `ad230a6`, `7c3a22d` | Ferramenta de benchmark, evidência «antes» e metas T1–T10 fixadas **antes** de qualquer alteração de arquitetura |
| `3b44a0b` | Fatia 1 (F04): classes `inference`/`compute` no Guardian (lista explícita) e `lane.calc` no gateway |
| `e6f4f93`, `14d6537` | `/ready` com `capabilities`; evidência «depois» da fatia 1 |
| `b233180` | Orçamento de tarefas por classe (S4); cenários novos; regressão completa em `14d6537` |
| `d0ab16d`, `bc38c42` | Fatia 2: medição «antes» do worker; classes `gpu`/`cpu` no worker e `lane.worker_gpu` |
| `30c7689`, `ab1ab87` | Ferramentas: guarda de portas e visão lenta no stub |
| `185b779` | Contrato de recursos de computação (`server/compute_resources.py`) |
| `ad55342`, `74f707a` | Documentação e evidência final «depois» |
| `6ceff8a` | F18: `frac()` limitado; `science.eval` isolado |
| `5bc3aa9` | BENCHMARK_RESULTS, FINDINGS_STATUS, README |
| `21be9c4` | Na sequência do Advisor: gramática numérica estrita (bypass do F18 com `_`) e `models` só como lista |

## 3. Metas T1–T10 (fixadas em `7c3a22d`)

| # | Meta | Resultado | Estado |
|---|---|---|---|
| T1 | Cálculo durante 2 chats de 15 s < 100 ms | Gateway 4–7,5 ms; Core 1,8–8,1 ms | **Cumprida** |
| T2 | Sondas com 1–100 chats: 0 % de erros e p95 < 100 ms | 0 % de erros; p95 9,2–24,9 ms (p99 até 99,9 ms com 100 chats) | **Cumprida** |
| T3 | Sem 503 até à capacidade da lane; acima dela, 503 só da camada de cálculo | 0 % de erros até 50 clientes. Com 100, 90 % de 503, todos `gateway-lane:calc` | **Cumprida.** Débito útil degradado a 100 clientes sem pausa (§6) |
| T4 | 0 resultados cruzados ou errados | 0 em todos os cenários | **Cumprida** |
| T5 | Inferência ≤ limite; débito de chats ±10 % | `max_inflight` = 1 sempre; 0,5/s antes e depois | **Cumprida** |
| T6 | Saturação sem falha global | `chat[100]`: 99,5 % de 503 da `lane.heavy` com `Retry-After`, 0,5/s servidos, sem erros de outro tipo; `mixed[100]`: sondas de cálculo 0 % de erros. Durante saturação de cálculo, admin p95 8,7 ms. Nada pendente para lá dos prazos | **Cumprida** |
| T7 | Cancelamento | `cancelled` +1, `active` volta a 0, pedidos seguintes servidos | **Cumprida** (já funcionava antes) |
| T8 | Modelo pendurado: cálculos 0 % de erros e p95 < 100 ms | 100 % de erros → 0 %, p95 11,6 ms | **Cumprida** |
| T9 | Modelo em baixo: cálculos sem erros, chat falha depressa | Cálculos 0 % de erros; chat 502 em 18 ms | **Cumprida** |
| T10 | Regressão | §5 | **Cumprida**, com as falhas preexistentes iguais |

## 4. Critérios de aceitação do pedido (§12)

| Critério | Estado | Onde |
|---|---|---|
| Cálculos não bloqueados por inferência, visão ou tarefas de chat | Cumprido | T1, T2, T8; worker e tarefas em BENCHMARK_RESULTS §5 |
| Filas com limites explícitos | Cumprido | CONCURRENCY_ARCHITECTURE §5 (todas as filas têm um teto configurável) |
| Saturação sem falha global | Cumprido | T6 |
| Cancelamento funcional | Cumprido | T7; `worker_cancel_test` 5/5 |
| Sem fugas de permissões nem resultados cruzados | Cumprido | 134 pedidos sem âmbito, todos 403; T4 |
| Nada fica pendente indefinidamente | Cumprido | Medido: fila de inferência 30 s, texto livre 20 s. Pedido em serviço com o modelo pendurado: limite ~95 s **derivado** do timeout do gateway, não medido (o medido foi 41 s, com retoma). Worker: prazo de 120 s com morte da árvore |
| Comportamento previsível depois de falhas | Cumprido | Recuperação após o modelo pendurado: 0/0 ativos e chat 200 em 2 s |
| Testes anteriores continuam a passar | Cumprido | §5 |
| Arquitetura expansível | Cumprido no contrato | COMPUTE_EXPANSION_PLAN; regras para motores ConstruPilot em WORKLOAD_ISOLATION §3 |
| Metas de latência baseadas na referência, sem manipulação | Cumprido | Metas no commit `7c3a22d`, antes das alterações. A primeira ferramenta, com defeitos, foi arquivada como substituída, não apagada |

## 5. Regressão

Houve duas corridas:
- **`6ceff8a`, regressão completa:** `evidence/stage_b/regression_final/`.
- **`21be9c4`:** depois da correção do bypass do F18 e da validação de `models`, que só tocam no worker e em `compute_resources`. Foram repetidas as suites afetadas: `evidence/stage_b/regression_21be9c4/`.

| Suite | Resultado | Comparação |
|---|---|---|
| `test_p2_*` | 96/96 OK em `6ceff8a` e em `21be9c4` | 71 no Gate A, mais 25 da Etapa B |
| `guardian_test_container` | 14/14 | Igual |
| Referência (`run_baseline.sh`) | smoke_clone, buffered_sse, revocation, admin_auth, phase2_units, build_ifc e build_dwg com rc=0; laboratório com 1 erro (`SystemRoot`, só Windows); supervisor rc=1 (túnel simulado sem DNS) | Idêntica a `regression_slice1` (diff vazio, ignorando os tempos) |
| `admin_keys_test` / `admin_persist_test` / `parity_test` / `channels_test` | 94/94, 10/10, 31/31, 39/39 | Iguais ao Gate A |
| `phase2_test` (stub v2) | 31 PASS / 1 FAIL e o `KeyError` final, em `6ceff8a` e em `21be9c4` | A falha `science` é a diferença intencional do Gate A: valor «2» correto, estado `unverified` (QUALITY_GATE_A §9.5). As 2 falhas de OCR do Gate A desapareceram porque o tesseract foi instalado **no contentor**; não é uma alteração de código |
| `worker_test_container` | 14 PASS / 1 FAIL (`pdf.search`), em `6ceff8a` e em `21be9c4` | Igual a `main` e a `regression_slice1` |
| `worker_cancel_test_container` | 5/5, em `6ceff8a` e em `21be9c4` | Igual |

## 6. Riscos residuais

1. **Isolamento de admissão, não de execução.** O Core e o gateway têm um event loop cada. Um handler que bloqueie o loop atrasa todas as classes. Os handlers conhecidos foram verificados (CONCURRENCY_ARCHITECTURE §4). Fica por medir `core_lab /ask` com `use_demo_rag` (numpy dentro de `async def`).
2. **Teto do cálculo a ~350–440/s.** A 100 clientes que ignoram o `Retry-After`, o débito útil cai para 55/s e o p95 sobe para 1,73 s. Clientes que respeitam a pausa obtêm 310/s com 17 % de 503. O `/ready` sob essa carga tem p99 de 1,03 s. Mitigação futura, se for preciso: corrigir o cliente, ou rejeitar mais cedo ou noutro processo. Não foi feito nesta etapa.
3. **Inferência a 1 por desenho.** O F05 só tem contrato. Subir a concorrência exige medir a VRAM e o Ollama real numa janela de ensaio autorizada, fora da instalação comercial.
4. **Worker CPU a 1.** A memória dos processos filhos (OCR/PDF) não foi medida. Um PDF longo ainda faz esperar outro PDF, mas não a visão nem os cálculos. `research.search` e `memory` continuam em processo, sem prazo de job. Estão limitados só pelo corpo de 12 MiB e, na pesquisa, por 1–8 consultas. O custo com entradas no limite não foi medido.
5. **Disjuntor diferido (D-B5).** Não há sinal de saúde fiável sem um backend real.
6. **Nada medido com inferência real nem no Acer.** Todos os números são de stub, em contentor.
7. **Estado por processo (F12).** As filas novas não são partilhadas entre processos. Isto é aceitável com um processo por componente, como hoje.
8. **«Project Mastery» não foi encontrado no repositório.** A compatibilidade garantida é só esta: campos aditivos e nenhum contrato alterado. Se houver um documento externo, deve ser comparado antes da Etapa C.
9. **Constatações abertas na área:**
   - F06: porta do Ollama fixa;
   - F20: buffer de respostas e SSE simulado;
   - F15: `op_status` em Linux.

## 7. Compatibilidade

Não há quebras de contrato. Os pontos a conhecer:
- Os 503 por saturação continuam a ser `server_overloaded` com `Retry-After`. Agora trazem também `X-Aurora-Busy-Layer`.
- O `/ready` mantém o código de estado e acrescenta `capabilities`.
- O worker passou a recusar com 422 (F18):
  - números com mais de 100 caracteres, expoente acima de 100 em valor absoluto, ou inteiros acima de 512 bits;
  - texto fora da forma `[±]d[.d][e±d]` ou `[±]d/d`, o que inclui sublinhados e dígitos não ASCII, que o `Fraction()` aceitava. O motor de ciência já recusava resultados acima de 128 bits.
- O `science.eval` corre agora num processo filho: p50 66 ms e máximo 89 ms em 10 pedidos medidos neste contentor. Em troca, ganha prazo e cancelamento.

## 8. Revisão do Advisor antes de concluir o Gate B (consulta 8)

A identidade do modelo Advisor não é verificável a partir da sessão. Fica registado como «Advisor».

Consulta feita depois do commit `5bc3aa9`, com a regressão completa ainda a correr.

| # | Constatação do Advisor | Verificação | Ação |
|---|---|---|---|
| 1 | **Bloqueante.** O F18 podia ser contornado com sublinhados PEP 515 no expoente (`'1e1_0000000'`), que a regex não via e o `Fraction()` aceita | **Confirmado:** 6,8 s de CPU | Gramática ASCII estrita antes do `Fraction()`, que rejeita `_`, dígitos não ASCII e formas mistas. Testes acrescentados. Depois: recusado em 0,01 ms (`21be9c4`) |
| 2 | A regressão completa corria em `6ceff8a`; uma alteração ao worker exigia repetir as suites afetadas | — | Repetidas `test_p2_*`, worker, cancelamento e `phase2_test` em `21be9c4` (§5) |
| 3 | BENCHMARK_RESULTS §3.4 dizia que a RSS «fica estável», mas os dados mostram subida nas duas corridas | Confirmado | Texto corrigido: números, causa como hipótese e nenhum teste de fuga feito |
| 4 | Admin: WORKLOAD_ISOLATION dizia «4 ms antes e depois», mas a corrida final deu 43 ms | Confirmado (n=1 por corrida) | Os dois documentos dizem agora 4/4/43 ms com n=1 |
| 5 | §5 deste documento tinha sido escrito antes do fim da corrida | — | Preenchido a partir dos logs |
| 6 | README com 95 testes (são 96); CONCURRENCY_ARCHITECTURE ainda dava `science.eval` como em processo | Confirmado | Corrigido |
| 7 | T6 citava a medida errada; «≤ ~95 s» apresentado como medido | Confirmado | T6 cita `chat[100]` e `mixed[100]`; os ~95 s estão marcados como derivados |
| 8 | `compute_resources.validate` aceitava `"models": "aurora-fast"` (uma string, lida como aliases de um carácter) | Confirmado pelo código | Rejeitado, com teste (`21be9c4`) |
| 9 | O §13 pedia cinco pontos de consulta; a fatia 2 e o contrato de recursos só foram revistos nesta consulta | Verdade | Registado em ADVISOR.md, com a correspondência |

**Veredicto do Advisor nesta consulta:** o Gate B não estava pronto a fechar por causa do ponto 1 e das afirmações dos pontos 3–5. Todos os pontos foram tratados como mostra a tabela. **Não houve** nova consulta ao Advisor depois destas correções.

## 9. Pedido

Aprovar o Gate B, com os riscos do §6. Esta etapa **não** autoriza produção, deploy nem merge para `main`. A Etapa C só começa com aprovação explícita.
