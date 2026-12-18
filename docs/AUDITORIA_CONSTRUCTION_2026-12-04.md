# Auditoria Aurora Construction — 2026-12-04

Ramo: `review/auditoria-construction-2026-12-04`, a partir de `ac6ce63` (HEAD de `main` à data). Ambiente: Linux, Python 3.12.3, `.venv` com `requirements.txt` e `.venv-lab` com `requirements-lab.txt`. Não houve acesso ao Acer, ao Ollama real nem ao túnel.

Classificação usada: **[EXECUTADO]** = teste corrido nesta auditoria; **[INFERÊNCIA REAL]** = medido contra a API em produção (sessão de 2026-12-03); **[SIMULADO]** = modelo substituído por um stub; **[LEITURA]** = verificação por leitura do código; **[HISTÓRICO]** = resultado de relatórios anteriores, não reproduzido.

## 1. Reprodução por componente

| Componente | Ficheiro / teste | Resultado | Classe |
|---|---|---|---|
| Core + Gateway + worker + Supervisor | `ops/smoke_clone.py` | 4 serviços a 200; sondagens `(200,401,200,404,401,200,403)`; volume 46.224 m³ | EXECUTADO |
| Unified — SSE | `aurora_unified/tests/test_buffered_sse.py` | 12/12 OK | EXECUTADO |
| Unified — revogação de chaves | `aurora_unified/tests/revocation_test.py` | 9/9 PASS | EXECUTADO |
| Laboratório — multiagente | `unittest discover -s experimental/rc575 -p test_rc_multiagent.py` | 15/15 OK | EXECUTADO |
| Laboratório — suíte completa | `experimental/rc575`, `unittest discover`, `python.wasm` SHA-256 `e5dc5a39…a763` (confere com `rc575_sandbox.PYTHON_DIGEST`) | 100/101; falha `test_rc_creative.test_audio_rejects_invalid_timeline` | EXECUTADO |
| Unified — harnesses `phase2_test`, `admin_*`, `channels_test`, `parity_test`, `supervisor*_test`, `control_center_test` | execução direta | não reprodutíveis: caminhos absolutos (`/home/claude/core`, `/tmp/aua_key*`, `dev/NOVO_MOTOR.txt`) e módulos fora do `sys.path` | EXECUTADO (falha de ambiente, já documentada em `docs/ARCHITECTURE.md`) |
| Manifesto de integridade | `sha256sum -c ops/integrity_manifest.sha256` em `ac6ce63` | 89/89 conferem | EXECUTADO |
| IFC/DWG (.NET) | — | não compilados (sem SDK .NET 10 neste ambiente) | não verificado |

## 2. Constatações

1. **O laboratório não é portável para Linux (menor).** `experimental/rc575/rc_audio.py:79` e `rc_creative.py:90` usam `os.environ["SystemRoot"]`. Em Linux, isto lança `KeyError` em vez de uma rejeição controlada.
   - Evidência: `test_rc_creative.test_audio_rejects_invalid_timeline` [EXECUTADO].
   - Não foi corrigido: o laboratório tem outro dono e outro estado de validação.
2. **O orquestrador abstém-se com dimensões C×L×A (corrigido).** `aurora_unified/orchestrator.py`, `s_concrete`: o extrator só aceitava `area_m2` + `thickness_cm`. Quando o modelo calculava a área (3,24), a verificação de ancoragem rejeitava-a.
   - Evidência: pedido «sapata 1,80 m x 1,80 m x 0,50 m» → `status: abstained` [INFERÊNCIA REAL, 2026-12-03].
3. **A pesquisa da memória é inutilizável para perguntas naturais (corrigido sem alterar o contrato).** `worker.op_memory` com `search` exige que **todos** os termos da pergunta estejam na mesma linha (`rc59_research.Corpus.search`).
   - Evidência: [LEITURA] e teste `RecallTests` [EXECUTADO].
   - O contrato de `search` mantém-se: a correção acrescentou a ação `recall`.
4. **As respostas não usam a memória (corrigido).** `s_chat` enviava apenas o pedido ao modelo.
   - Evidência: [LEITURA]; diagnóstico de 30 problemas: 70 %, com 2/4 referências legais inventadas [INFERÊNCIA REAL, 2026-12-03].
5. **Não havia validação das referências citadas pelo modelo (corrigido).** Diplomas inventados (por exemplo «DL 134/2014») passavam sem aviso [INFERÊNCIA REAL, 2026-12-03].
6. **`/v1/aurora/memory` com `put` exige `name`.** Sem ele, a resposta é a mensagem pouco clara «expected string or bytes-like object» [INFERÊNCIA REAL]. Não foi alterado; fica documentado no script de importação.

## 3. Correções neste ramo

- `aurora_unified/concrete_parse.py` (novo): leitor determinístico de `a x b x c` (mm/cm/m), número de elementos e desperdício.
  - Ancora os valores escritos e calcula a área em Decimal, sem modelo.
  - Abstém-se se faltar uma dimensão ou se houver ambiguidade.
  - O caminho antigo (área + espessura) mantém-se.
- `aurora_unified/orchestrator.py`:
  - `s_concrete` usa primeiro o leitor determinístico;
  - `s_chat` recupera notas da memória do próprio cliente e injeta-as com regras de cópia literal;
  - devolve `memory_used` e `validation.references_grounded` / `ungrounded_references`;
  - `options.memory=false` desliga a memória.
- `aurora_unified/worker.py`: ação de memória `recall`, que devolve notas inteiras por sobreposição de termos (≥ 2 termos e ≥ 40 % da pergunta), com SHA-256.
- `aurora_unified/app.py`: aceita `action: recall`.
- `aurora_unified/registry.py`: descrição das capacidades atualizada.
- `ops/integrity_manifest.sha256`: 5 entradas atualizadas ou adicionadas; 90/90 conferem.
- `ops/test_construction_engines.py` (novo): 19 testes.
  - Leitor: aceitação T1–T8 e casos-limite.
  - `recall`: 3 testes.
  - Ponta a ponta com Core, Gateway e worker reais e um Ollama **[SIMULADO]**.
- `ops/construction/knowledge_v1.jsonl` e `import_knowledge.py`: 6 unidades validadas, gravação sem substituir notas existentes e teste de persistência num processo novo.

## 4. Verificação de não regressão (após as alterações)

| Teste | Resultado | Classe |
|---|---|---|
| `ops/test_construction_engines.py` | 19/19 OK | EXECUTADO + SIMULADO (modelo) |
| `ops/smoke_clone.py` | igual à linha de base (46.224 m³, sondagens idênticas) | EXECUTADO |
| `test_buffered_sse.py` | 12/12 | EXECUTADO |
| `revocation_test.py` | 9/9 | EXECUTADO |
| `test_rc_multiagent.py` | 15/15 | EXECUTADO |
| Laboratório completo | 100/101, a mesma falha pré-existente (constatação 1) | EXECUTADO |
| `sha256sum -c ops/integrity_manifest.sha256` | 90/90 | EXECUTADO |

## 5. Pendente

- A inferência real com memória ainda não foi medida. É preciso instalar no Acer e correr `import_knowledge.py` e, depois, `--verify-only` num processo novo.
- Nenhuma aprendizagem permanente fica demonstrada antes desse teste.
- Ensaio em Windows: `ops/INSTALL_AURORA.ps1` (verificação de integridade) e `ops/APPLY_UPDATE.ps1`.
- O `recall` é lexical. Uma recuperação semântica com `aurora-embed-m3` fica para uma fase seguinte.

## 6. Teste de persistência com inferência real (2026-12-04, PC «cmrenov», Windows)

Instalação a partir do commit `8a9e2ef`, verificado por SHA-256, em `C:\temp\aurora-core`. Resultados da instalação:

- integridade 90/90;
- `smoke_clone` igual à linha de base;
- `test_construction_engines`: 15 OK e 4 saltados, porque o Ollama real está na porta 11434;
- SSE 12/12 e revogação 9/9.

Modelos usados no Ollama local: `qwen3:4b-instruct-2507-q4_K_M` (aurora-pro), `granite3.3:2b` e `bge-m3`.

Script: `ops/construction/real_persistence_test.py`. O teste foi feito em duas fases, com processos separados:

1. **Gravar:** foram gravadas as 6 unidades validadas e os serviços foram desligados.
2. **Verificar:** novo arranque com a mesma chave de teste, sem qualquer contexto, e com perguntas reformuladas, diferentes das do diagnóstico.

Evidência: `docs/evidencias/persistencia_inferencia_real_2026-12-04.{json,log}`.

| Pergunta (reformulada) | Com memória [INFERÊNCIA REAL] | Sem memória [INFERÊNCIA REAL] |
|---|---|---|
| Diploma base do RJUE | PASSOU: DL 555/99 e DL 10/2024, citados literalmente; 21 s | FALHOU: inventou «DL 104/2008», assinalado como `ungrounded_references` |
| Largura útil mínima de portas em percurso acessível | PASSOU: 0,77 m, DL 163/2006, Anexo 4.9.1 | FALHOU: 90 cm e normas brasileiras (NBR) |
| Regime e regulamento SCIE | PASSOU: DL 220/2008 e Portaria 1532/2008; 55 s | FALHOU: respondeu sobre o Brasil |
| Sapata 1,80 x 1,80 x 0,50 m | 1.62 m³, determinístico, 15 ms | — |
| 4 sapatas 1,20 x 1,20 x 0,40 m | 2.304 m³, determinístico, 15 ms | — |

**Resultado:** persistência e aplicação com memória 3/3, contra 0/3 sem memória; cálculo 2/2.

A memória sobreviveu ao reinício dos processos, foi recuperada a partir de perguntas inéditas e foi aplicada corretamente.

**Limites:**

- A validação de referências só deteta números no formato «N/AAAA». Normas como «NBR 9635» não são assinaladas. Fica como melhoria seguinte.
- O teste correu numa instalação local de teste, não na produção do Acer.
- Foram usadas 3 perguntas, uma por unidade legal. As unidades 0003, 0005 e 0006 foram gravadas, mas não interrogadas.

## 7. Formação por ciclos: base de conhecimento v2 e diagnósticos com inferência real (2026-12-04)

Todos os resultados desta secção são **[INFERÊNCIA REAL]** com o aurora-pro, num PC local, através de `/v1/aurora/run`. Cada pergunta foi feita duas vezes, com `options.memory=false` e com `true`, um pedido de cada vez. A correção é automática (`ops/construction/benchmarks/grade.py`, com testes próprios) e foi revista à mão nas falhas.

**Base de conhecimento** (`ops/construction/knowledge_v2.jsonl`): 31 unidades, das quais 29 validadas.

- 15 métodos de cálculo validados por dedução, nos domínios de estática, resistência dos materiais, betão armado, aço, madeira, solos, dinâmica, sismos, térmica, acústica, CPM, hidráulica, armaduras e terras.
- 10 diplomas e normas verificados em fontes oficiais: CCP, DL 273/2003, SCE, RRAE, RTIEBT, IVA, NF DTU 20.13, entre outros.
- 1 regra de jurisdição.

| Ciclo | Benchmark | Sem memória | Com memória | Respostas cortadas (sem/com) | Referências não suportadas (sem/com) |
|---|---|---|---|---|---|
| Diagnóstico inicial (03/12, `chat/completions`) | AC-DIAG-01 | 70 % | — | 6/30 | 2 inventadas |
| 1 (código `19a0f2f`) | **AC-DIAG-02, inédito** | 48 % | **73 %** | 18 / 9 | 4 / 1 |
| 1 | AC-DIAG-01, com sobreposição com a memória | 65 % | 73 % | 20 / 12 | 2 / 1 |
| 2 (código `421e7b5`) | **AC-DIAG-03, inédito, criado depois das correções** | 65 % | **85 %** | 4 / 2 | 3 / 2 |

A linha do diagnóstico inicial não é diretamente comparável com as outras: usou outro *endpoint*, outro limite de tokens e outra correção, feita à mão. A comparação válida é entre «sem» e «com» memória dentro do mesmo ciclo.

**Diagnóstico do ciclo 1 e correções aplicadas no ciclo 2 (commit `421e7b5`):**

1. A causa dominante eram as respostas cortadas a 512 tokens: 18/30 sem memória. Passou a haver uma regra de resposta concisa por omissão (`options.concise=false` desliga-a). Resultado: 4/30.
2. A recuperação lexical falhava por causa dos plurais, de números e unidades a contar como termos, e de «máxima/mínima» estarem na lista de palavras ignoradas. Na sapata, era recuperada a nota das vigas.
3. A regra da memória («se as notas não responderem, di-lo») levava a Aurora a recusar quando a nota era irrelevante. Passou a dizer: ignora as notas irrelevantes e nunca recuses só por isso.

**Lacunas ainda abertas no ciclo 2** (verificadas à mão):

- **P29:** dados inventados num pedido subespecificado. A Aurora assumiu 1200 kN e 200 kPa. Já foi corrigido neste ramo (regra «não inventes valores; lista os dados em falta»), mas o efeito ainda **não foi medido**.
- **P04:** erro aritmético do modelo no cálculo da inércia. É preciso encaminhar o cálculo para os motores determinísticos (`calculations.science`).
- **P18:** o atalho determinístico do volume responde só ao volume e omite a cofragem pedida. O orquestrador deve detetar pedidos compostos.
- **P28:** a rampa acessível não está na memória. A Aurora respondeu «1:12», uma regra estrangeira; o valor correto é 6 % para desníveis até 0,6 m. Falta acrescentar unidades de acessibilidade, e a validação de referências não deteta normas estrangeiras.

**Evidência:** `docs/evidencias/diagnostico_ciclo1_2026-12-04.{json,log}` e `docs/evidencias/diagnostico_ciclo2_2026-12-04.{json,log}`. Cada resposta guarda o texto completo, a nota recuperada, o estado e o tempo.

**Contaminação dos benchmarks:**

- O AC-DIAG-02 foi usado para diagnosticar a recuperação. Por isso, os sinónimos acrescentados às unidades 0012 e 0018 e a dobragem de plurais foram afinados com ele, e deixou de ser inédito.
- O AC-DIAG-03 foi corrido uma vez e já foi analisado. Para medir o ciclo 3 é preciso um AC-DIAG-04 novo.

## 8. Ciclo 3 (2026-12-04/05): acessibilidade, normas estrangeiras, pedidos compostos, capacidade da memória

**Classificação:** inferência real (Ollama local, `aurora-pro` = qwen3:4b-instruct-2507-q4_K_M), PC «cmrenov», via `POST /v1/aurora/run`.
Evidências: `docs/evidencias/ciclo3_diag4_results.json`, `docs/evidencias/ciclo3_diag4.log`.

### 8.1 Alterações
| Ficheiro | Alteração | Teste |
|---|---|---|
| `ops/construction/knowledge_v3.jsonl` | +6 unidades AC-KU-0032…0037 (DL 163/2006, Anexo 2.2.1–2.2.3, 2.3.1–2.3.2, 2.4.1–2.4.3, 2.5.1–2.5.3, 2.5.5–2.5.6, 3.3.2), conferidas na transcrição da OA | importação: 35/35 notas gravadas |
| `aurora_unified/orchestrator.py` | `FOREIGN_NORM`: normas de outro país (NBR, ABNT, ADA, ACI, ASCE, AISC, IBC, NFPA, ANSI, ASTM) não presentes no pedido nem nas notas → `references_grounded=false`, `validation.foreign_norms` e limitação | `ForeignNormTests` (2), `test_foreign_norm_is_flagged` (E2E simulado) |
| idem | `CONCISE`: jurisdição portuguesa e Eurocódigos NP EN por omissão | `test_concise_rule_sets_portuguese_jurisdiction` |
| idem | Pedido composto (volume + cofragem/armadura/custo…): plano `[concrete, chat]`; o volume exato do motor entra como facto e o resto é gerado e assinalado (`deterministic_parts`) | `CompositePlanTests` (2), 2 E2E simulados |
| `aurora_unified/worker.py` | Capacidade da memória por chave configurável: `AUA_MEMORY_MAX_NOTES` (256) e `AUA_MEMORY_MAX_BYTES` (16 MiB). O limite fixo de 32 notas recusou 3 unidades da KB v3 (diag4.log, 23:23) | `MemoryCapacityTests` (3) |

Testes: `ops/test_construction_engines.py` 35/35 OK aqui; no PC 35 OK com 7 E2E saltados (porta 11434 ocupada pelo Ollama real). `aurora_unified/tests/*_test.py`: resultado idêntico antes e depois (sem regressão introduzida; 14 dos 15 falham já na base neste ambiente).

### 8.2 AC-DIAG-04 (inédito, 30 itens)
Escrito depois das correções, nunca usado na formação nem nas sondas. **Limite de independência:** o mesmo autor escreveu as unidades e o benchmark; os itens P26–P28 (acessibilidade) testam temas cobertos pela KB v3 com redação diferente.

| | sem memória | com memória |
|---|---|---|
| Corretor automático | 23,5/30 (78 %) | 28,0/30 (93 %) |
| Após revisão manual | 23,5/30 (78 %) | **27,5/30 (92 %)** — P30 rebaixado a PARCIAL (diz que a norma não cobre o tema, mas pede dados) |
| Respostas truncadas | 1 (P02, resultado já dado) | 1 (P02) |
| Mediana do tempo | 24,4 s | 28,0 s |

Ganhos com memória: P17 (RJUE: sem memória inventou «DL 13/2022»), P19 (peso de varões), P26 (rampa: sem memória «1:12», critério ADA; com memória 8 % para 0,40 m), P27 (escadas: sem memória 0,80 m/0,27 m), P28 (corredor de habitação: sem memória 1,20 m; com memória 1,1 m).
P18 (laje 8 × 5 × 0,20 m: volume + cofragem) passou pelo novo plano `[concrete, chat]`: 8 m³ exato + 40 m².

Falhas que persistem (com e sem memória):
- **P06** — f_yd do A500: o modelo usa f_yk = 360 MPa (correto: 500 MPa → 434,8 MPa). Lacuna de conhecimento → unidade sobre classes de aço para armaduras (NP EN 1992-1-1 / LNEC E 460) no ciclo 4.
- **P20** — área de paredes: somou só duas paredes (37,80 m² em vez de 48,60 m²) → 34,11 m² (correto 44,91 m²). Erro de raciocínio geométrico → candidato a motor determinístico de medições (perímetro × pé-direito − vãos).

Os resultados dos ciclos 1–3 usam benchmarks diferentes; as percentagens não são diretamente comparáveis entre ciclos, só dentro de cada ciclo (com/sem memória).

## 9. Integração dos motores de cálculo do ConstruPilot (2026-12-05)

**Pedido:** «integra os motores do ConstruPilot». **Classificação:** inferência real (PC «cmrenov», `aurora-pro`), via `/v1/aurora/run`.
Evidências: `docs/evidencias/motores_diag5_results.json`, `confirmacao_diag6*_results.json`, `confirmacao_diag7_results.json`.

### 9.1 O que foi integrado (`aurora_unified/cp_engines/`)
| Motor | Origem | Alteração |
|---|---|---|
| `structuro_ec2.py` — armaduras de flexão/esforço transverso, NP EN 1992-1-1 | ConstruPilot `backend/engines` @ e33554d | nenhuma |
| `structuro_ec3.py` + `structuro_profiles.py` + `structuro_check.py` — perfis IPE/HEA/HEB/UPN, NP EN 1993-1-1 | idem | só imports relativos |
| `beam.py` — estática de vigas (`beam_response`) | `structuro_calc.py` linhas 273-367 | nenhuma; + `simply_supported`, `cantilever` (Aurora) |
| `medicoes.py`, `materiais()` | Aurora | — |

Os motores do ConstruPilot que dependem de plantas DWG/DXF (`metre/*`) e de Pydantic/serviços não foram integrados nesta fase. O repositório do ConstruPilot foi só lido, sem alterações.

### 9.2 Como funciona
Plano `[calc, chat]` quando o pedido tem números e termos de cálculo. O motor é pré-selecionado por regras (`cp_engines_catalog.hint`) e o modelo só copia os valores. Cada parâmetro tem de estar escrito no pedido; aceita conversões cm/mm↔m e números por extenso. Os vãos das paredes são lidos por regra (`parse_openings`), sem o modelo. O resultado do motor entra como facto e o modelo explica-o; a resposta começa com «Cálculo determinístico (motor X): …» e indica `deterministic_parts`. Os parâmetros inventados são recusados e os parâmetros desconhecidos são ignorados e indicados. Quando há dúvida, o motor não é usado e fica registada uma limitação.

### 9.3 Resultados
| Medição | Sem memória | Com memória |
|---|---|---|
| **AC-DIAG-05** (inédito, 15 cálculos, 1.ª medição) | 13/15 (87 %) | 13/15 (87 %) |
| AC-DIAG-04 (não inédito: serviu para motivar a integração) — regressão | 25,5/30 (85 %; antes 78 %) | 29,0/30 automático (97 %; antes 93 %) |

As falhas do AC-DIAG-05 (P08: resumo incompleto; P10: motor não usado) e as falhas encontradas nas confirmações AC-DIAG-06/07 foram corrigidas:
- parâmetro extra γ_M0 recusado;
- o modelo não escolhia o motor;
- **o modelo omitia os vãos e o motor devolvia uma área "líquida" sem desconto, um erro silencioso**.

Confirmação final AC-DIAG-07 (não inédito): paredes com vãos 3/3 OK (35 m², 44,91 m²).
Os números das confirmações **não são** medição independente. A próxima medição honesta exige um benchmark novo.

Testes: `ops/test_construction_engines.py` 51/51 OK (aqui) e 51 OK com 10 E2E saltados (PC); `aurora_unified/tests` idênticos antes/depois.

### 9.4 Comparação com ChatGPT, Claude e Gemini
`ops/construction/benchmarks/compare_models.py` coloca a Aurora e os três modelos (chaves só por variáveis de ambiente) a responder às mesmas perguntas. Produz a nota automática e uma folha de **revisão cega** para engenheiros (respostas anónimas e baralhadas; a chave fica à parte). **Só avaliação:** as respostas dos modelos externos não entram na memória nem em treino. Os termos destes fornecedores proíbem usar as respostas para desenvolver modelos concorrentes. As lacunas que a comparação revelar são corrigidas com unidades AC-KU tiradas de fontes oficiais. Ainda não foi executado: requer chaves de API (custo por pedido) e a autorização do utilizador.
