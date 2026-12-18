# Estado das constatações (referência: `docs/audit/project-absolute/FINDINGS.md`)

| ID | Estado | Evidência | Pendente |
|---|---|---|---|
| F01 | **Corrigido (Etapa A)** | `test_p2_f01_auth.py` (12); sonda B 429→200 | Isolamento por cliente atrás do túnel exige `AUA_CLIENT_IP_HEADER` (configuração externa, autorização própria) |
| F02 | **Corrigido no caminho do concreto (Etapa A; fecho com níveis de validação)** | `test_p2_f02_units.py`; sonda F `completed 43,2` → `abstained`; sonda A igual ao estado anterior à Fase II | Outros motores numéricos (F07, chat/visão); `science`/`table` com verificação semântica |
| F03 | **Corrigido no Unified (Etapa A)** | `test_p2_f03_authz.py` (20); sonda G 200→403, upstream `[]` | F16 (routers do Core com a chave mestra), Etapa E |
| F04 | **Corrigido (Etapa B), com modelo simulado** | Cálculo durante 2 chats lentos: 29 053 ms → 4–7,5 ms (gateway) e 14 s → 2–8 ms (Core). Sondas com 1–100 chats: 65–98 % de erros → 0 %. `test_p2_stage_b_isolation.py`, `test_p2_stage_b_worker.py`; BENCHMARK_RESULTS §2–§5 | Isolamento de **admissão**, não de execução (um event loop por processo). Teto de cálculo ~350–440/s; a 100 clientes sem pausa o débito útil cai para 55/s (BENCHMARK_RESULTS §3.1). Validação com inferência real em ambiente de ensaio |
| F05 | **Parcial (Etapa B): só contrato** | A inferência continua a 1 por desenho (VRAM não declarada). `server/compute_resources.py` e `test_p2_stage_b_resources.py` (6) definem como acrescentar GPUs ou servidores sem somar VRAM. Só é reportado no estado | Ligar o encaminhamento ao caminho de inferência e medir a concorrência real por GPU (COMPUTE_EXPANSION_PLAN §3) |
| F06 | Aberto | Porta do Ollama fixa, inalterada | O contrato de recursos é o caminho previsto (COMPUTE_EXPANSION_PLAN §3, passo 1) |
| F12 | Aberto (fora do âmbito da Etapa B) | Estado de nó único; as filas novas também são por processo | Etapa D |
| F18 | **Corrigido (Etapa B)** | `frac()` limitado (100 caracteres, \|expoente\| ≤ 100, inteiros ≤ 512 bits); `science.eval` em `ISOLATED`; gramática ASCII estrita (`21be9c4`, contra o bypass com `_`). `'1e10000000'`: 8,0 s → recusado em 0,02 ms. `test_p2_stage_b_worker.py` (2 testes); `evidence/stage_b/f18/` | — |
| F20 | Aberto | Respostas `/v1` em buffer e SSE simulado, inalterados | Streaming real precisa de mudar o envelope do Guardian; diferido |
| F07–F11, F13–F17, F19, F21–F26, S01–S12 | Abertos | Ver FINDINGS.md da auditoria | Etapas C a G |

## Testes abertos e preexistentes (idênticos antes e depois; não contam como aprovados)

- **Laboratório.** `test_rc_creative.test_audio_rejects_invalid_timeline` falha com `KeyError: 'SystemRoot'` (só Windows).
- **`supervisor_test.py`.** 2 falhas: o túnel simulado não resolve DNS no contentor.
- **`control_center_test.py` e `supervisor_health_test.py`.** 8 e 5 falhas, respetivamente.
- **Executados no fecho do Gate A** (stack isolada): `admin_keys_test` 94/94, `admin_persist_test` 10/10, `parity_test` 31/31 e `channels_test` 39/39. O `phase2_test` tem diferenças intencionais documentadas (QUALITY_GATE_A §9.5) e 2 falhas de OCR por falta de tesseract no contentor.

## Riscos residuais

Etapa A: QUALITY_GATE_A §7. Etapa B: QUALITY_GATE_B §6.

## Critérios de produção (nenhum declarado cumprido)

Não declaro o sistema pronto para produção. Antes disso, no mínimo:
1. As Etapas B a E aprovadas, em particular a superfície do Core (F16). O F04 está corrigido com modelo simulado, mas falta validá-lo com inferência real.
2. Os 5 testes que precisam de instalação viva executados numa instalação de ensaio.
3. `AUA_CLIENT_IP_HEADER` configurado e validado atrás do túnel real, com autorização.
4. As chaves existentes revistas face às quebras de compatibilidade (QUALITY_GATE_A §6).
5. Inferência real avaliada com um conjunto de casos de concreto escritos por pessoas. Até aqui, todas as respostas de modelo foram **simuladas**.
