# Metas de aceitação da Etapa B (fixadas antes da medição «depois»)

Registadas no mesmo commit que a ferramenta corrigida e **antes** de qualquer alteração de arquitetura. Não são ajustadas depois de ver os resultados. Se uma meta falhar, o resultado é reportado como falhado.

Origem das metas:
- **T1** vem do roteiro da auditoria (`docs/audit/project-absolute/12-ROADMAP.md`, P1-1, «Sonda E: cálculo < 100 ms com chats lentos ativos»).
- As restantes derivam do comportamento em repouso medido no «antes» ou de requisitos explícitos do pedido da Etapa B (§12).

O modelo é **simulado**: estas metas avaliam a arquitetura de admissão e não o desempenho de GPU.

| # | Meta | Medida |
|---|---|---|
| T1 | O cálculo durante 2 chats lentos (cenário F04 da auditoria, 15 s) responde 200 em **< 100 ms**, pelo gateway e direto ao Core | `f04.calc_via_gateway[*].ms`, `f04.calc_direct_core[*].ms` |
| T2 | Sondas de cálculo em carga aberta (10/s) durante 1–100 chats simultâneos: **0 % de erros** e p95 < 100 ms | `mixed[n].calc_probes_open_loop_10_per_s` |
| T3 | Só cálculos, 1–100 clientes em ciclo fechado: sem 503 até à capacidade declarada da lane de cálculo (ativos + fila). Acima dela, os 503 vêm **só** da camada de cálculo (`X-Aurora-Busy-Layer`) e nunca da fila de inferência | `calc[n]["status|code|layer"]` |
| T4 | **0 resultados cruzados ou errados** em todos os cenários (entradas distintas por pedido) | `cross_or_wrong_results` |
| T5 | A inferência continua limitada: concorrência efetiva no servidor de modelo ≤ ao limite configurado (1 por omissão). Débito de chats bem-sucedidos dentro de ±10 % do «antes» | `model_server_SIMULATED.max_inflight`, `chat[n].throughput_ok_per_s` |
| T6 | Saturação sem falha global: com 100 chats, as filas têm limite explícito, os pedidos recusados recebem 503 com `Retry-After`, nenhum pedido fica pendente para lá dos prazos configurados e o processo continua a responder | `chat[100]`, `mixed[100]`, estado após a carga |
| T7 | Cancelamento: um cliente que sai liberta a vaga (contador `cancelled` +1, `active` volta a 0) e o pedido seguinte é servido | `cancel` |
| T8 | Modelo **pendurado**: os cálculos continuam com 0 % de erros e p95 < 100 ms | `hung.calc_probes_1_per_s_during_hang` |
| T9 | Modelo **em baixo**: os cálculos continuam com 0 % de erros. O chat falha depressa com erro explícito, sem esperar pelo prazo máximo | `down` |
| T10 | Regressão: `test_p2_*` (71), `guardian_test_container` (14/14) e a referência com as mesmas falhas preexistentes; testes novos da Etapa B a passar | logs em `evidence/stage_b/` |
