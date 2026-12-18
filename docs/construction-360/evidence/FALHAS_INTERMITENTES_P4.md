# Falhas intermitentes: CI e document worker (Fase IV, §10)

**Classificação:** execuções reais neste contentor de laboratório (4 vCPU Xeon 2.1 GHz, Python 3.13) e artefactos reais do CI. Nada foi simulado. **Não se declara nada resolvido apenas porque uma execução seguinte passou.**

## Resumo
| # | Falha | Causa | Estado |
|---|---|---|---|
| 1 | CI, `phase2 48/49`: `FAIL per-key concurrency cap (max_conc=1) -> one 429 {0: 200, 1: 200}` (run 47373642687, head d26e770, nas duas tentativas) | **TOCTOU real** no middleware Guard (`aurora_unified/app.py`): o limite de concorrência por chave era verificado **antes** do `await` da leitura do corpo e o contador só era incrementado **depois**. Dois pedidos com corpo lento passavam ambos | **Corrigido**: verificação e reserva sem `await` entre elas. Teste determinístico `tests/test_p2_conc_cap.py`: falhava com "2 != 1" antes da correção, passa depois (6/6 execuções).
- **Transferido para o PR #1** (`1b3a841`, autorização própria), com verificação antecipada mais verificação autoritativa sem `await`.
- Teste: 10/10 falham antes e 10/10 passam depois.
- Stress (`docs/engineering/phase2/tools/conc_cap_stress.py`): 200/200 pedidos entram com o limite 3 antes, e exatamente 3 depois. Sem fugas nem deadlock, latência equivalente.
- O PR #2 usa agora o mesmo desenho. |
| 2 | Local, `phase2`: "scanned PDF → OCR → evidence" e "image: vision(sim) + OCR(real) cross-check" sob contenção de CPU | O Tesseract excede o limite de 15 s por página quando a CPU está saturada. Antes, a resposta dizia erradamente "sem texto legível" | **Não resolvido.** A resposta passou a ser honesta (`status: abstained`, `reason: ocr_unavailable`, páginas indicadas, "não significa que o documento não tenha texto"). A falha **reproduz-se** sob carga. A decisão sobre o remédio cabe ao proprietário (ver opções) |
| 3 | CI, run 47393786321 (head ff83cb7): 63 erros `TypeError: get_logger() takes 1 positional argument` em `unit (3.12)`, `unit (3.13)` e `regression` | **Não intermitente.** Saiu o `opentelemetry-api` 1.46.0 (dependência transitiva do FastAPI, sem versão fixada), que tornou keyword-only os argumentos de `get_logger`. O FastAPI 0.165.0 passa-os por posição | **Corrigido** com `opentelemetry-api<1.46` em `requirements.txt` e 1.45.3 no lock. Reproduzido num ambiente limpo: 4 erros com 1.46.0, OK com 1.45.3. **Transferido para o PR #1** (`eb37cd3`, autorização do proprietário): antes da correção, nesse ramo e num ambiente limpo, 62 erros em 3.13 e 3.12; depois, CI verde (run 47406920309). O `main` continua sem a versão fixada até o PR #1 ser integrado |
| 5 | CI, run 47397867400 (head ae3739a), `unit (3.12)`: `test_cloudflared_setup_isolates_clients_and_ignores_direct_spoofing`, "a second tunnel client is not penalised" | **Colisão real de hash** no `FailureLimiter` (`authlimit.py`): uma única tabela de 4096 slots com salt aleatório por processo. Dois clientes distintos partilham o contador com probabilidade de 1/4096. **Medido:** 39 em 200 000 instâncias (o esperado é cerca de 49). Não é um defeito do teste: em produção, um cliente inocente podia ser bloqueado pelas falhas de outro | **Corrigido:** sketch count-min de profundidade 2 (duas tabelas com salts independentes; bloqueia apenas se ambas excederem o limite; nunca subestima). **Medido depois:** 0 em 200 000. Teste determinístico com colisão forçada numa tabela: `test_hash_collision_in_one_row_does_not_block_an_innocent_client`. **Transferido para o PR #1** (`eb37cd3`). Medido com `docs/engineering/phase2/tools/limiter_collision_check.py`: bloqueios falsos 54/200 000 com o desenho anterior e 0/200 000 com o novo; atacante não bloqueado ao atingir o limite: 0/2000 nos dois desenhos. A probabilidade residual é de cerca de 1/4096² por par; **não é zero** |
| 4 | Fase III, worker 14/15 durante a avaliação com llama.cpp | **Hipótese, não provada:** a mesma contenção de CPU (OCR) | Não reproduzido isoladamente |

## Ensaios (`docs/engineering/phase2/tools/repro_phase2.sh`, sem repetições automáticas)
Cada iteração faz stack up `--fresh`, `parity_test`, `phase2_test` e stack down, e regista as portas e os processos que sobram.

| Condição | Ficheiro | phase2 49/49 | Duração do phase2 | load1 | Falhas |
|---|---|---|---|---|---|
| Inativo, antes das correções | `p4_repro/idle.tsv` | **10/10** | 15.5–17.5 s | 0.2–0.7 | nenhuma |
| Carga (8 ciclos ativos), antes das correções | `p4_repro/load.tsv` | 1/10 | 28.8–47.8 s | 6.5–11.5 | `p4_repro/load_fails.txt` (OCR e vision(sim)) |
| Carga (8 ciclos ativos), depois das correções | `p4_repro/load_fixed.tsv` | 2/10 | 34.6–52.5 s | 4.7–10.4 | OCR 8×, vision(sim)+OCR 3× (`p4_repro/load_fixed_fails.txt`) |

**Observações:**
- `parity_rc` foi 0 em todas as 30 iterações.
- Nenhuma iteração deixou portas ocupadas nem processos órfãos (`leftover_ports = -`). O estado partilhado e a limpeza não explicam as falhas.
- A falha do limite de concorrência **não apareceu localmente** em nenhuma das 30 iterações. Só se manifestou no CI, com temporização diferente. Por isso a correção é sustentada pelo teste determinístico, não pelas execuções que passaram.
- Duração do phase2 no CI: cerca de 17 s nas execuções que falharam e cerca de 16 s nas que passaram. **A falha do CI não foi de carga**, mas da corrida descrita no ponto 1.

## Verificação alterada (documentada, mesmo critério)
`tests/phase2_test.py`, a verificação "per-key concurrency cap" foi reescrita como **CHANGED CHECK (Phase IV)**:
- primeiro, um pedido SLOWFOREVER mantido aberto (o cliente desiste aos 3 s);
- depois, um segundo pedido, que tem de receber 429;
- 2,5 s depois, o lugar livre tem de dar 200.

O critério ("com max_conc=1, um segundo pedido simultâneo recebe 429") **não mudou**. Mudou apenas a forma de criar a simultaneidade, que deixou de depender da sorte da temporização.

## Corrida residual não corrigida
O limite `daily_requests` em `app.py` tem a mesma forma de TOCTOU suave: verificação e incremento separados por `await`. O efeito máximo é exceder a quota diária em alguns pedidos simultâneos. **Fica reportado e não foi alterado nesta fase**, porque mexe na contabilidade de quotas.

## Opções para o OCR sob carga (decisão do proprietário)
1. Aumentar o limite por página (hoje 15 s). Simples, mas atrasa as respostas sob carga.
2. Limitar o OCR em simultâneo (fila) para não competir com a inferência.
3. Manter o comportamento atual (abstenção honesta) e tratar o teste de integração sob carga como condição fora de especificação.

O executor **não alterou os limites** sem decisão do proprietário.
