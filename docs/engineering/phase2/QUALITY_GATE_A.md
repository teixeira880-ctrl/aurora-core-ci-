# Quality Gate A — F01, F02, F03

**Ramo:** `engineering/project-absolute-phase2`. Parte de `3a42fe7` (fim da auditoria). Commit de referência «antes»: `dad5b7e`.
**Estado:** apresentado para aprovação. **Evidência «depois» tirada no commit `77cefb2`** (`evidence/after/COMMIT.txt`). **A Etapa B não foi iniciada.**
**Classificação da evidência:**
- **[REAL]**: código e processos reais (Core, Gateway, worker, cálculo `server/compute.py`).
- **[SIMULADO]**: respostas de modelo vindas de um stub com guião, em `127.0.0.1:11434`.
- Não houve inferência real em nenhuma medição. Nenhum resultado aqui mede a qualidade de um modelo.

## 1. Resumo

| Constatação | Problema original (reproduzido antes) | Depois | Estado |
|---|---|---|---|
| **F01** Bloqueio global de autenticação | 31 chaves inválidas → a chave **válida** recebia 429 (`before/audit_probe.json`, B) | Chave válida 200 do mesmo cliente e de outros (`after/audit_probe.json`, B; `after/gate_a_probe.json`) | Corrigido, com limitações (§6) |
| **F02** Unidades e papéis | Texto «18 mm» com o LLM a ler `thickness_cm=18` → 43,2 m³ marcado `deterministic: true`; o correto é 4,32 (`before/stub_model_probe.json`, F) | Abstém-se (`out_of_range`). Com confirmação e a mesma leitura do LLM → abstém-se (`llm_disagreement`). Leitura correta confirmada → 4,32 [SIMULADO+REAL] | Corrigido no caminho do concreto |
| **F03** Âmbitos/modelos contornáveis via orquestrador | Chave `scopes=[orchestrate], models=[aurora-fast]` → `/v1/aurora/run` 200 com pedido upstream ao modelo `pro` (`before/stub_model_probe.json`, G) | 403 `permission_denied`, zero pedidos upstream (`after/stub_model_probe.json`, G) | Corrigido nos caminhos do Unified |

## 2. Alterações (commits)

| Commit | Conteúdo |
|---|---|
| `dad5b7e` | Referência no mesmo contentor e evidência «antes» |
| `9c13dc5` | F01: `authlimit.FailureLimiter`. O Guard valida a chave antes de contar falhas |
| `2c41bfe` | F03: `authz.Policy` central, com negação por defeito, aplicada a todos os caminhos |
| `1189e46` | F02: `units.py` e `calc_inputs.py`; reescrita de `s_concrete`; plausibilidade em `/v1/calculations`; `science`/`table` deixam de declarar determinismo sem validação |
| `91a3109` | F02: teste de regressão («a confirmação não é um contorno») |
| `3a0c1ec` | Evidência «depois» e sonda do gate |
| `8b83b52` | F03: testes de cobertura de rotas, alias `aurora-vision` e cadeia de documentos; texto de integração em `server/admin_api.py:144` sem `aurora-vision` |
| `77cefb2` | F02: `deterministic`, `result` e `parsed` descrevem só o passo que responde (não passam de um passo para o seguinte); testes do caminho por ficheiro e de fugas na cadeia |

Ficheiros modificados (`git diff --stat dad5b7e 77cefb2 -- aurora_unified server`): 13 ficheiros, +1265/−53.
- **Novos:** `aurora_unified/authlimit.py`, `authz.py`, `units.py`, `calc_inputs.py`, `tests/p2_env.py`, `tests/test_p2_f01_auth.py`, `tests/test_p2_f02_units.py`, `tests/test_p2_f03_authz.py`.
- **Alterados:** `aurora_unified/app.py`, `orchestrator.py`, `aua_defs.py` (+`aurora-vision`), `config.py` (comentário).
- **Única linha fora do Unified:** `server/admin_api.py:144`. O texto de integração deixa de anunciar `aurora-vision` como modelo de chat; é consequência direta do novo alias.
- **Não tocados:** motores do Core, gateway legado, Supervisor, Dashboard, laboratório, instalação do Acer, configuração externa.

## 3. Como cada correção funciona

### F01
- `keystore.lookup` corre primeiro. Uma chave válida **nunca** consulta nem alimenta o limitador.
- As falhas contam em três níveis:
  - por cliente: 30/60 s, IPv4 ou IPv6 agrupado por /64;
  - por identificador de chave conhecida (revogada, suspensa ou expirada): 30/60 s;
  - disjuntor global: 600/60 s, aplicado **só** a pedidos não autenticados.
- A tabela de contadores tem tamanho fixo (4096 slots, blake2b com sal) e não faz eviction. Uma inundação de IPs novos não reinicia o contador de quem já está bloqueado.
- Cabeçalhos de IP (`CF-Connecting-IP`, `X-Forwarded-For`) são ignorados, salvo configuração explícita (`AUA_CLIENT_IP_HEADER`). Mesmo configurados, só valem se o par TCP estiver em `AUA_TRUSTED_PROXIES`.

### F03
- `authz.Policy` reúne âmbitos, modelos (verificados **depois** de resolver o alias) e motores.
- A tabela `STEP_RULES` mapeia cada passo do orquestrador para (âmbito, motor). Um passo sem mapeamento é recusado (403); uma cadeia que não seja lista não vazia com ≤16 passos é recusada (400).
- Aplica-se em todos estes caminhos:
  - chat, responses e messages, com e sem streaming;
  - embeddings;
  - tarefas (falham cedo);
  - `/v1/aurora/run`;
  - documentos e imagens: a cadeia forçada não pode ser substituída pelo cliente;
  - ficheiros `.txt`: precisam de `documents` e o chat precisa de `chat`;
  - visão: exige o modelo `aurora-vision`.
- `orchestrate` deixou de conceder implicitamente os âmbitos dos passos.

**Cobertura por classe de caminho pedida** (os testes estão em `test_p2_f03_authz.py`, salvo indicação em contrário):

| Classe | Cobertura |
|---|---|
| Gateway (rotas diretas) | `test_compat_apis_and_streaming_respect_model_list`, `test_embeddings_model_list`, `test_vision_alias_is_not_a_chat_or_embedding_model` |
| Todas as rotas montadas | `test_every_route_has_an_explicit_rule` (enumera `app.routes`; só `/health`, `/ready`, `/v1/models` e `/v1/capabilities` dispensam âmbito) e `test_unknown_route_is_denied` (404/405, nada a montante) |
| Orquestrador | `test_audit_probe_G_…`, `test_chat_scope_and_model_restriction_hold_inside_run`, `test_explicit_chat_chain_needs_chat_scope`, `test_unmapped_step_denied`, `test_engine_allowlist_applies_per_step`, `test_every_planned_step_is_mapped` |
| Workers (visão) | `test_vision_model_requires_authorisation` (nenhuma chamada a `vision.observe`) e `test_client_chain_cannot_replace_forced_image_chain` |
| Rotas alternativas | `/v1/documents/analyze`: `test_documents_route_chain_is_checked_per_step`. Ficheiro `.txt`: `test_documents_key_cannot_chat_through_text_file`. Tarefas: `test_task_path_fails_fast`, `test_chat_task_respects_model_list` |
| Streaming | Mesmo caminho do chat (SSE em buffer): `test_compat_apis_and_streaming_respect_model_list` |
| Legados | **Fora do âmbito alterado.** O `gateway/gateway_app.py` não tem restrições de modelo por chave e fica **aberto** (constatação existente; Etapa E) |
| Chamadas internas | O orquestrador chama `_core_chat`, `policy.pick_model`, `require_step` e `require_model("aurora-vision")`, e os testes acima cobrem-no. Os routers v8x do Core com a chave mestra ficam **abertos** (F16, Etapa E) |

### F02
- **Parser Decimal.**
  - Aceita formatos PT e internacionais, milhares com espaço, NBSP e espaço estreito.
  - Números como «1.240» e «1,240», com parte inteira diferente de zero, são **ambíguos**, e o sistema abstém-se.
- **Unidades.** mm, cm, dm, m, km, os respetivos ², ³ e %, com fatores exatos e dimensão L/L²/L³.
- **Papéis.** área, espessura, comprimento, largura, altura, volume e desperdício, por palavra-chave; cada papel tem de ter a dimensão compatível.
- **Elementos construtivos.** São detetados; um elemento não suportado leva à abstenção.
- **Proveniência.** Cada entrada guarda o span do texto de origem.
- **Abstenção.** 14 códigos, entre eles:
  - ambiguidade, intervalo («15-20 cm»), negativo ou sem unidade;
  - dimensão errada;
  - papel ambíguo, grandeza inexplicada, excesso de dados;
  - fora do intervalo plausível.
- **Acordo com o LLM.** O LLM tem de ler valor **e unidade** tal como estão escritos, e essa leitura tem de coincidir com a determinística. Caso contrário, o sistema abstém-se.
- **Determinismo.** `deterministic: true` só depois de validar as entradas; o cálculo é feito pelo Core. Locais que podem pôr `true`, e o que os protege:
  - `s_concrete` (`orchestrator.py`): `resolve_concrete` + acordo com o LLM + cálculo no Core. Cobre o texto e também o caminho por ficheiro `document → extract:concrete → concrete` (`test_file_route_18mm_old_llm_answer_is_not_deterministic`, `test_file_route_correct_reading_is_deterministic`).
  - `s_table`: só com mapeamento determinístico de operação e coluna.
  - `/v1/calculations` (`app.py`): campos tipados validados com Decimal (sem bool, NaN ou Inf) e plausibilidade.
  - `s_science` põe sempre `false`; `s_document`, `s_image`, `s_plans` e `s_chat` nunca põem `true`.
  - **Agregação numa cadeia.** Antes de cada passo (exceto `extract:concrete`, que só prepara) são limpos `deterministic`, `result` e `parsed`. A flag da resposta final descreve apenas o passo que a produziu. Antes desta correção, `["concrete","chat"]` devolvia a resposta do chat com `deterministic: true`, e `["table","concrete"]` com abstenção mantinha `true` e o resultado da tabela; ambos os casos foram reproduzidos pelos testes antes de corrigir (`test_deterministic_flag_does_not_leak_into_a_later_chat_answer`, `test_abstaining_step_clears_an_earlier_deterministic_result`). As cadeias planeadas pelo sistema não eram afetadas; só as escolhidas pelo cliente.
- **`science`.** Passa a `unverified`, sem determinismo, porque só verifica presença.
- **`table`.** Só é determinística com mapeamento determinístico.

## 4. Evidência antes → depois

Todos os ficheiros estão em `docs/engineering/phase2/evidence/`.

| Ensaio | Antes | Depois |
|---|---|---|
| Sonda B (`audit_probe.py`): chave válida após 31 inválidas | **429** | **200** [REAL] |
| Sonda F (`stub_model_probe.py`): «18 mm», LLM antigo | `completed`, 43,2, `deterministic: true` | `abstained` / `out_of_range` [SIMULADO+REAL] |
| Mesmo caso + `confirm_out_of_range` (`gate_a_probe.py`) | — | `abstained` / `llm_disagreement` |
| «180 mm», leitura correta | — | `completed`, **43,2**, determinístico |
| «18 mm», leitura correta e confirmada | — | `completed`, **4,32** |
| LLM lê «180 mm» como 180 cm | — | `abstained` / `llm_disagreement` |
| «1.240 m2» | — | `abstained` / `ambiguous_number` |
| Caminho por ficheiro (PDF diz «18 mm», LLM antigo; teste unitário com worker falso) | — | `abstained`, nunca determinístico, sem cálculo no Core [SIMULADO] |
| Sonda G: `orchestrate` + `models=[aurora-fast]` | run 200; upstream `qwen3:4b…` (pro) | run **403**; upstream `[]` [REAL+SIMULADO] |
| Chat direto `aurora-pro` com a mesma chave | 403 | 403 |
| Sonda E (cálculo durante 2 chats de 15 s) | ≈29 s | ≈29 s em todas as execuções (29 023–29 036 ms). **Inalterado: é a Etapa B (F04)** |

## 5. Testes executados

| Conjunto | Antes (`dad5b7e`) | Depois | Nota |
|---|---|---|---|
| `test_p2_*.py` (novos) | — (os módulos não existem em `dad5b7e`) | **58/58 OK** | 12 (F01) + 20 (F03) + 26 (F02). Os defeitos foram reproduzidos no código antigo pelas sondas «antes» (§4) |
| `ops/smoke_clone.py` | rc=0 | rc=0 | |
| `test_buffered_sse.py` | 12 OK | 12 OK | |
| `revocation_test.py` | 9 PASS | 9 PASS | |
| `admin_auth_test.py` | 43 PASS | 43 PASS | |
| Laboratório | 100/101 | 100/101 | **Aberto, preexistente:** `test_audio_rejects_invalid_timeline` (`KeyError: 'SystemRoot'`, só Windows) |
| `supervisor_test.py` | 50 PASS / 2 FAIL | 50 PASS / 2 FAIL | **Aberto, preexistente:** túnel cloudflared simulado sem DNS no contentor |
| `control_center_test.py` | 17 PASS / 8 FAIL | 17 / 8, mesmos nomes | **Aberto, preexistente** |
| `supervisor_health_test.py` | 14 PASS / 5 FAIL | 14 / 5, mesmos nomes | **Aberto, preexistente** |
| Builds .NET (IFC, DWG) | OK | OK | |
| `admin_keys_test`, `admin_persist_test`, `phase2_test`, `parity_test`, `channels_test` | **NÃO EXECUTADOS** | **NÃO EXECUTADOS** | Precisam de uma instalação viva (`/tmp/aua_key*`, portas 8000/8001, `dev/NOVO_MOTOR.txt`). **`admin_keys_test` e `parity_test` exercitam superfície alterada (motores, `/v1/calculations`) e são cobertura em falta.** Por inspeção, os valores de cálculo que usam (10×10 cm, 100×10 cm, 240×18 cm) estão dentro dos limites |

Desempenho (sonda C, sem inferência, 3 execuções por lado, medidas em `dad5b7e` contra `1189e46`; `after/perf_C_3x_before_after.json`). As alterações posteriores não tocam no caminho medido (cálculo direto). `extra_tests/` foi tirado igualmente em `dad5b7e` contra `1189e46`.

| Concorrência | rps antes | rps depois |
|---|---|---|
| 1 | 318–377 | 351–386 |
| 8 | 536–691 | 612–701 |
| 32 | 496–595 | 529–567 |

Os intervalos sobrepõem-se, por isso **não há diferença mensurável**: uma execução isolada chegou a sugerir −23 %, mas era ruído. Os limites por chave por omissão comportam-se como antes: com 12 pedidos válidos em paralelo, cerca de 3–4 dão 200 e os restantes 429; a proporção exata varia com o escalonamento (`gate_a_probe.json`).

## 6. Quebras de compatibilidade (decisões para o utilizador)

1. **[SUBSTITUÍDO pelo fecho do Gate A, §9]** ~~`/v1/calculations` rejeita valores fora do intervalo plausível com 400 `input_out_of_range`.~~ Os pedidos passam com `"confirm_out_of_range": true`.
   - Na sonda A, 4 vetores que davam 200 passam a 400: 1 m²×1 cm, 0,1 m²×0,1 cm, 10⁶ m², 10 m²×5000 cm.
   - Com confirmação, os 4 voltam a 200, **com valor exato igual ao esperado** (`gate_a_probe.json`).
   - **Justificação dos limites** (`calc_inputs._DEFAULT_LIMITS`, ajustáveis com `AUA_CALC_LIMITS`):
     - espessura entre 0,03 e 3,00 m. Abaixo de 3 cm já não é uma laje de betão corrente, e é exatamente aí que cai o erro mm↔cm (18 mm lido como 18 cm);
     - área entre 0,01 e 200 000 m²;
     - desperdício entre 0 e 25 %.
   - **Risco:** camadas finas reais de 1–2 cm (betonilhas) passam a exigir confirmação. O Dashboard não tem caixa de confirmação; mostra o erro.
   - **Alternativa, se preferir:** aplicar a plausibilidade só ao caminho em linguagem natural e não ao endpoint de campos tipados. **Decisão pendente.**
2. **Chaves só com `orchestrate`** deixam de obter chat, documentos ou cálculo através de `/v1/aurora/run`. Precisam dos âmbitos de cada passo.
   - Uma chave com lista `models` explícita sem `aurora-vision` recebe 403 na análise de imagem. Uma lista vazia continua a significar «todos».
   - **Remediação:** PATCH da chave na administração (acrescentar `chat`/`documents`/`calc`, ou `aurora-vision`). **As chaves reais não foram alteradas.**
3. **O NL do concreto exige papel e unidade.** «laje com 240 m2 e 18 cm», sem «espessura», abstém-se se não houver forma de atribuir os papéis. Uma única grandeza em L² sem papel é tratada como área.
4. **`science` e `table` com mapeamento por LLM** deixam de devolver `deterministic: true` (estado `unverified`).

## 7. Riscos residuais (honestos)

- **F01:**
  - A chave é consultada **antes** do limitador. Um cliente bloqueado recebe 429, mas o custo de testar uma chave é o mesmo. A proteção é contra inundação e bloqueio de terceiros, não contra adivinhação: essa defesa é a entropia da chave (`token_urlsafe(36)`, 288 bits).
  - **Atrás do túnel cloudflared, todos os clientes aparecem como 127.0.0.1** enquanto `AUA_CLIENT_IP_HEADER=CF-Connecting-IP` não for definido. Nessa situação não há isolamento por cliente; os níveis por chave e global continuam ativos. Definir a variável na instalação do Acer é **configuração externa que exige autorização própria**.
  - Os 429 do limitador não são registados no ledger (evita amplificação de escrita); fica apenas o contador em memória (`fails.stats()`). Colisões de hash entre clientes não autenticados são possíveis (4096 slots). O estado reinicia com o processo.
- **F02:**
  - O caminho NL continua a precisar do LLM para concordar; se o LLM falhar, o sistema abstém-se, mas não inventa.
  - Os papéis dependem de palavras-chave PT/EN; há frases válidas que vão abster-se (falsos negativos aceites).
  - **F07** (números não verificados no chat e na visão) continua por resolver.
  - `science` só verifica presença.
- **F03:** os routers v8x do Core continuam acessíveis com a chave mestra fora do Unified (**F16**, Etapa E). O gateway legado não tem restrições de modelo por chave.
- **Inalterado, por estar fora da Etapa A:** F04 (bloqueio da concorrência: cálculo de 29 s durante chats lentos), F06 (porta 11434 fixa) e as restantes constatações.

## 8. Recomendação do Advisor

Revisão independente (ver `ADVISOR.md`, consultas 2 e 3), com todos os pontos tratados acima:
- vetores com confirmação e valor exato;
- caso de contorno por confirmação testado;
- testes não executados declarados;
- desempenho repetido 3×;
- limites do F01 explícitos;
- quebras de compatibilidade listadas.

Recomendações registadas:
- consulta 2: *«Gate A can be presented once 1–3 are resolved; do not start Stage B.»*
- consulta 3: *«Gate A is presentable once 1–4 are done.»*

## 9. Fecho do Gate A (aprovação condicional de 2026-12-04)

A aprovação foi condicional e **não autoriza produção, deploy nem merge.** As condições pedidas foram tratadas assim:

### 9.1 Plausibilidade: níveis de validação (decisão do utilizador, revista pelo Advisor)

`aurora_unified/plausibility.py` separa cinco níveis:
- **A. Matemática.** Valor finito, não booleano, regras de sinal.
- **B. Dimensional.** Unidade fixada pelo nome do campo, ou papel e dimensão no texto livre.
- **C. Plausibilidade técnica.** Faixas **heurísticas da Aurora, não normas**, por material e elemento (por exemplo `concrete.screed.thickness` 0,5–10 cm; `concrete.layer.thickness` 3 cm–3 m).
- **D. Conformidade regulamentar.** Sempre `not_assessed`.
- **E. Aprovação profissional.** Sempre `not_assessed`.

**Endpoint tipado `/v1/calculations`:**
- **As rejeições são as mesmas de antes da Fase II.** São o contrato do motor do Core (`server/lab_v6.py` `Volume`: área ≤ 10⁹ m², espessura ≤ 10⁵ cm, desperdício ≤ 1000 %, ≤ 6 casas decimais), aplicado pelo próprio Core. Não foi criado nenhum limite novo.
- **Um valor invulgar dá 200** com `validation.warnings[]`, cada aviso com `rule_id`, faixa, base e justificação.
- **Campos acrescentados:**
  - `validation.levels`;
  - `validation.schema = 2`;
  - `context.element`, opcional no pedido;
  - `numerical_exactness`, que deteta arredondamento a 28 dígitos com a mesma fórmula do Core.
- **Compatibilidade:** `confirm_out_of_range` continua a ser aceite e `out_of_range_confirmed` continua a ser devolvido.
- **Aceitação:** os 17 vetores da sonda A dão o mesmo estado e o mesmo valor que `before/audit_probe.json`, apenas com campos novos (`evidence/gate_a_closure/audit_probe_A_replay.json`).

**Texto livre:**
- Exige valor, unidade, dimensão e papel coerentes.
- Fora da faixa **do elemento detetado**, abstém-se e pede confirmação.
- `confirm_out_of_range` nunca levanta outro código; o teste percorre todos os códigos e inclui o LLM a ler 180 mm como 180 cm.
- «Betonilha 1 cm» é aceite sem confirmação. «Laje 1 cm» pede confirmação. «Laje e betonilha» abstém-se (`ambiguous_element`).

Testes novos:
- aplicações legítimas: espessura pequena, betonilha, superfície grande, desperdício alto, valores extremos dentro do contrato;
- limites do contrato;
- arredondamento;
- elemento desconhecido;
- confirmação sem contorno.

**Asserções alteradas (com motivo):**

| Teste | Antes | Agora | Motivo |
|---|---|---|---|
| `DirectApi.test_plausibility_and_confirmation` | 5000 cm → 400 | substituído por `test_plausibility_is_a_warning_not_an_error`: 200 com aviso | Decisão do utilizador |
| `gate_a_probe.py` `F02_direct_5000cm` | regista o 400 | regista 200 e avisos | Mesma decisão |
| `test_p2_f01_auth` (cabeçalho com lista) | usava o 1.º valor | usa o par | Fronteira de confiança (§9.3) |

### 9.2 Chaves
- Ferramenta só de leitura `aurora_unified/tools/key_migration_report.py`, documentada em [KEY_MIGRATION.md](KEY_MIGRATION.md).
- Parte do uso observado, sugere apenas o que esse uso exige, e responde `unknown` quando não há uso.
- Não imprime tokens nem hashes. **As chaves reais não foram tocadas.**

### 9.3 Cloudflare

[CLOUDFLARE_CLIENT_IP.md](CLOUDFLARE_CLIENT_IP.md) cobre a topologia, a configuração recomendada (`CF-Connecting-IP`, proxies `127.0.0.1,::1`), a fronteira de confiança e os testes.
- Código: um cabeçalho com vários valores passa a ser ignorado e usa-se o par.
- **O Acer não foi alterado.**

### 9.4 Caminhos legados, workers e chamadas internas
- **Gateway legado (`gateway/`).** Não é arrancado pelo supervisor (`supervisor/manager.py:126-130` só arranca Core, worker e Unified) e escuta só em loopback. Fica fora de serviço, documentado, e a remoção fica para a Etapa E.
- **Worker.** Exige `X-Worker-Token` (comparado com `hmac.compare_digest`) e recusa arrancar sem ele. Coberto pelo teste de processo real `test_p2_internal_trust.py`.
- **Core.** Só o Unified tem a chave do Core. A política por chave é aplicada no Unified antes de qualquer chamada ao Core ou ao worker (`test_every_route_has_an_explicit_rule` e testes F03). F16 (routers v8x com a chave mestra) continua aberto, para a Etapa E.

### 9.5 Testes pendentes: executados num ambiente isolado

A stack descartável `tools/integration_stack.py` corre em loopback, com dados em `/tmp` e Ollama SIMULADO. Os testes não foram editados. Resultados em `evidence/gate_a_closure/`, todos regenerados no commit `0b08206` (`COMMIT.txt`); o `channels_test` foi corrido sobre uma cópia da árvore com o mesmo conteúdo. Nesse commit: referência igual à de antes (3 falhas preexistentes), `test_p2_*` 71/71, sondas B, F e G corrigidas, sonda A idêntica a `dad5b7e`:

| Teste | Resultado | Notas |
|---|---|---|
| `admin_keys_test` | **94/94** | Código alterado (motores, `/v1/calculations`) |
| `admin_persist_test` | **10/10** | Depois de reiniciar a stack com os mesmos dados |
| `parity_test` | **31/31** | |
| `channels_test` | **39/39** | Num repositório git temporário criado por `make_live_repo.sh`; nunca no repositório real |
| `phase2_test` antes (`dad5b7e`) | 47 PASS / 2 FAIL | As 2 falhas são de OCR: o contentor não tem tesseract |
| `phase2_test` depois, stub original | 27 PASS / 5 FAIL, interrompe no `KeyError` | O stub reconhece o pedido pelo texto antigo do prompt; ver abaixo |
| `phase2_test` depois, stub v2 | 29 PASS, interrompe no `KeyError` | |
| **cópia** do `phase2_test` com 1 linha alterada (entrada da tarefa), stub v2 | **46 PASS / 3 FAIL** | 2 de OCR (ambiente) e `science` (intencional) |

O `phase2_test` encontrou um defeito real do F02, que foi corrigido (`9112d03`). Em «volume de betão de uma laje de 240 m2», a palavra «volume» ligava-se ao 240 m2. Uma palavra-chave anterior só se liga agora quando é adjacente.

As diferenças que ficam no `phase2_test` são **intencionais** e não editei o teste:
1. `science` devolve `unverified` em vez de `completed`, porque só verifica presença (F02).
2. Na tarefa, «… espessura 18 cm 7%» abstém-se: um «7%» sem papel pode ser inclinação ou desperdício, e o papel não é adivinhado. Daí o `KeyError` no script.
3. O stub original do LLM conhece apenas o prompt antigo. A variante `tools/stub_ollama_v2_SIMULATED.py` acrescenta o esquema novo **sem alterar o original**.

**Continua pendente antes de produção:**
- OCR real (tesseract);
- `science` e `table` com verificação semântica;
- revisão do `phase2_test` para o contrato novo, que depende de aprovação.
