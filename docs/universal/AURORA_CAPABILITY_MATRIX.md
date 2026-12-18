# Aurora — matriz de capacidades

Classificações: MISSING · EXPERIMENTAL · PARTIAL · IMPLEMENTED_UNVERIFIED · VERIFIED_SIMULATED · VERIFIED_REAL · BLOCKED · PRODUCTION_READY.

**VERIFIED_REAL** exige inferência ou execução real observada, com evidência. Neste documento, "real" significa sempre **pesos reais em CPU, no contentor, com um runtime de desenvolvimento** (`ops/dev/ollama_llamacpp_adapter.py`), salvo indicação em contrário. Nada aqui foi medido no Acer nem em GPU.

**Nenhuma linha é PRODUCTION_READY.** Esta matriz não substitui a revisão independente: o parecer do Advisor está em `AURORA_ADVISOR_REVIEWS.md`.

## Chat (produto central) — ramo `claude/aurora-universal`

| Capacidade | Estado | Evidência |
|---|---|---|
| Conversação com inferência real (Core/Guardian → modelo) | VERIFIED_REAL (CPU, contentor) | `evidence/e2e_conversations_real_2026-12-08.json` |
| Histórico persistente por chave (SQLite) | VERIFIED_REAL | idem (`after_restart_messages: 7` após reiniciar o Gateway); `tests/test_conversations.py` |
| Isolamento entre chaves (ler, alterar, apagar, enviar, regenerar, exportar; listar e pesquisar; enxertar mensagens) | VERIFIED_SIMULATED (6 rotas + lista/pesquisa) + VERIFIED_REAL (GET e lista) | `test_other_key_sees_exactly_what_a_missing_id_gets`; e2e `other_key_get: 404` |
| Pesquisa de conversas (título e conteúdo) | VERIFIED_REAL | UI: `search_hits 1`, `search_miss 0` |
| Edição de mensagens (ramo novo, sem sobrescrever) | VERIFIED_REAL | e2e `edit_branch_answer_has_42`; UI `edited_answer: 42` |
| Regeneração (resposta irmã) | VERIFIED_REAL | e2e `regenerate_status 200`; UI `2/2` |
| Navegação entre ramos | VERIFIED_REAL (UI) | UI `branch_switch_back` |
| Cancelamento da geração | VERIFIED_REAL (runtime de desenvolvimento) | e2e `cancel_status: cancelled`, `runtime_aborted_generation: true` (contador do adaptador), sem resposta parcial guardada; o turno seguinte responde em 1,19 s. **No Acer (Ollama) não foi medido** |
| Instruções personalizadas por conversa | VERIFIED_SIMULATED (entrega ao modelo) | o teste confirma que seguem como mensagem de sistema; o efeito no modelo real não foi medido |
| Modos Auto, Rápido, Raciocínio, Código, Investigação, Criativo | PARTIAL | São instruções de sistema e escolha entre os **dois** modelos existentes. Não são modelos distintos nem um router |
| **Model Router (modo Auto)** | PARTIAL | `aurora_unified/router.py`. Classificador determinístico (v2.1: código, matemática, conhecimento, conversa), tabela de rotas com base medida, política da chave (F03), decisão guardada em `meta.route`. Testes: `test_router.py`, `test_conversations.py`. Classificador medido sobre os itens dos datasets públicos e sobre um conjunto pt-PT escrito pelo executor (`evidence/bench/CLASSIFIER_NOTES.md`). **Faixa exata** (`exactlane.py`): o modelo escreve o programa, o `exactmath` calcula, e a resposta mostra o programa. É usada só se a tabela medida a puser em primeiro lugar para matemática, e só no primeiro turno, sem memória. O prompt é o mesmo do benchmark (verificado por teste). Testes: `test_exactlane.py` (core simulado). **Tabela medida gravada** (`data/route_table.json`, protocolo general-v4, calibração + held-out em CPU; `evidence/bench/heldout/README.md`). Nenhuma categoria cumpriu a regra pré-registada para sair da base, pelo que o Auto responde com o aurora-pro, exceto em chaves restritas. No held-out, o aurora-pro teve 223/300 contra 180/300 do aurora-fast (McNemar p < 0,0001). Ainda não há evidência de ganho do router sobre um modelo único |
| **Benchmarks independentes** (raciocínio, programação, conhecimento geral) | PARTIAL | `ops/bench/general`: GSM8K, ARC-Challenge, MMLU (MIT ou CC-BY-SA-4.0), HumanEval (MIT), MBPP (CC-BY-4.0). Revisões fixas com sha256, amostras com seed, protocolo congelado (general-v2), intervalos de Wilson e McNemar exato. O avaliador foi validado: as 164 soluções de referência do HumanEval e as 257 do MBPP passam, incluindo o ramo "função inteira". Corrida real em curso (pesos reais em CPU) |
| **Reasoning Engine** (experimental, desligado) | NOT_VERIFIED_BENEFIT (held-out real, teste primário **rejeitado**) | `aurora_unified/reasoning/` não é importado por `app.py` nem por `worker.py`. O modelo escreve uma formulação tipada (dados, cálculos e unidades) e o Aurora calcula-a com o `exactmath`. As verificações são determinísticas: dados fundamentados no enunciado, constantes, uso dos dados, dimensões e unidade pedida, sinal. Há uma reparação e uma contestação da abstenção. A verificação é por concordância com uma resposta independente do modelo. Protocolo `ops/bench/reason/PROTOCOL.md` (v1.2, congelado antes do held-out). **Held-out real (n = 64, CPU):** com a política primária, 5 erradas contra 11 do plain (6–0, p = 0,016), mas 9 corretas perdidas, acima da margem de 4: rejeitado. O verificador de unidades gera muitos falsos positivos com um modelo de 4B (42/64 abstenções do motor sozinho). Testes: `test_reasoning.py` (20). Evidência: `evidence/reason/` |
| **Sandbox do avaliador de código** | VERIFIED_SIMULATED (escape tests) | `ops/bench/sandbox.py`: uid 65534, namespaces de utilizador, rede, montagens e PID, raiz só de leitura, ambiente vazio, rlimits. 14 testes de fuga (`ops/bench/test_sandbox.py`). Só no Linux e só para avaliar benchmarks: **não é** a execução de código do produto |
| **Matemática exata ("o modelo formula, a Aurora calcula")** | PARTIAL | `aurora_unified/exactmath.py`: gramática AST fechada, frações exatas e limites de custo; nada é executado e corre também no Windows. Testes: `test_exactmath.py`. O ganho está a ser medido na suite `gsm8k_exact`. Ainda não está ligado ao chat |
| **Contas individuais** | VERIFIED_SIMULATED + VERIFIED_REAL (e2e) | `aurora_unified/accounts.py` com as rotas `/v1/auth/*`. Hash scrypt; sessões opacas guardadas em hash; isolamento, quotas e F03 por conta, através de um registo de política no keystore; limitador de login próprio. 17 testes (`test_accounts.py`). e2e real (`evidence/intelligence/verify_e72afca/e2e_memory_real.json`): login 200/401, `/v1/auth/me` com identidade de conta, outra conta recebe 404, logout invalida o token. **Só API e CLI: sem ecrã de login no cliente**. Altera o Guard do gateway: precisa de revisão |
| **Memória pessoal** (opt-in por mensagem, `memory: true`) | VERIFIED_SIMULATED + VERIFIED_REAL (e2e) | `conversations.py` usa a memória do worker por dono. Guarda só com pedido explícito ("lembra-te…"). e2e real: nota guardada e recuperada noutra conversa (resposta "Tejo."); sem a flag, sem notas; outra conta sem notas. **O e2e real cobre um único facto, com uma pergunta quase idêntica à frase guardada**, e não mede a recuperação em geral. **Recuperação medida** num conjunto pt-PT escrito pelo executor (25 notas, 52 perguntas; `ops/bench/memory/`, `evidence/memory/recall_v1_lexical.json`). Método lexical atual: lexical 25/27; **paráfrases 2/17**; negativas 6/8 sem notas. Em 2 negativas trouxe uma nota errada: "Como se chama o meu gato?" devolveu a nota do cão. Este conjunto serve de dev: qualquer melhoria tem de ser medida num conjunto novo, escrito antes de afinar. **Recuperação por embeddings medida e ligada no worker, desligada por defeito** (`semantic_recall.py`, bge-m3 ONNX local; licença MIT declarada só no cartão do modelo). Ativa só com `AUA_MEMORY_EMBED_DIR`. O limiar e o piso (0,60 e 0,60) foram escolhidos no dev e congelados. **Com piso igual ao limiar, a regra lexical não altera o resultado**: a seleção é feita só por embeddings, com abstenção abaixo de 0,60. Métrica pré-registada no teste (20 notas, 44 perguntas, escrito antes da afinação, corrido uma vez): objetivo 35 contra 22 do lexical. Análise emparelhada *post hoc* (`paired_posthoc.py`): 37/44 contra 25/44, McNemar p = 0,0018. Falhas: 5 paráfrases e 2 negativas com nota errada. Em-processo, neste contentor, o caminho de `op_memory` reproduz 44/44 dos resultados medidos (não foi feito através de HTTP `/run`). **Arranque a frio** (`evidence/memory/coldstart_cpu.txt`): o modelo carrega em 2,4 s; nota curta 0,06 s; nota longa (512 tokens) 1 s. Há um orçamento de 20 s por pedido (`AUA_MEMORY_EMBED_BUDGET`): acima dele responde pelo método lexical e indica-o. Com 256 notas longas, foram precisos 8 pedidos para o modo por embeddings entrar. **Não medido:** notas com mais de 512 tokens, que são truncadas no embedding; a cache não persiste entre reinícios do worker. Testes: `test_semantic_recall.py`. Não está ativa no Acer |
| Modo Engenharia (motores determinísticos) | VERIFIED_REAL | e2e `engineering_has_46.224`: o modelo extrai os parâmetros, o motor de volume de betão calcula |
| Exportação JSON | VERIFIED_SIMULATED | o teste confirma que a exportação contém a árvore completa de mensagens |
| Apagar conversa | VERIFIED_SIMULATED | `secure_delete` + checkpoint do WAL; o teste confirma que o texto apagado não fica nos ficheiros da base de dados |
| Contabilização de tokens nas respostas | VERIFIED_SIMULATED | `test_tokens_are_accounted` (síncrona e em segundo plano). O runtime de desenvolvimento estima os tokens do prompt |
| **Respostas progressivas (streaming de tokens)** | **PARTIAL** | Cadeia completa Core → Guardian → Gateway → cliente, com rota própria `/v1/core/chat/stream`; `/v1/chat/completions` não mudou e continua em `buffered-sse`. Verificado com pesos reais em CPU, através do adaptador de desenvolvimento, num runtime que não é de produção: primeiro token em 0,13 s contra 3,57 s para a resposta inteira, com débito igual (13,9 contra 12,9 tokens/s); o cancelamento interrompe a geração (contador do adaptador). `evidence/e2e_stream_real_2026-12-09.json`. No cliente, o texto progressivo só foi verificado com uma ponte de teste que oferece `requestStream` (`evidence/ui_stream_*`). Ainda não há ponte Electron/Capacitor com streaming nem decisão de CORS. Não foi testado com Ollama real nem no Acer. Altera o Core: precisa da revisão do proprietário |
| Cliente web novo `apps/aurora-universal/web` | VERIFIED_REAL **só através de uma ponte injetada** (Chromium, desktop e 390 px) | `evidence/ui_universal_{dark,light}_2026-12-09.json`, capturas `ui_live_*`; temas claro e escuro; 0 erros de consola. Pela inspeção do código, o Gateway não tem CORS: o cliente precisa de uma shell (Electron/Capacitor) ou de uma decisão de CORS; ver `apps/aurora-universal/README.md` |
| Tema claro, tema escuro e deteção do tema do sistema (cliente novo) | VERIFIED_REAL (Chromium, `colorScheme` claro e escuro, inferência real) | `evidence/ui_universal_light_2026-12-09.json`; contraste AA dos tokens em `evidence/design/contrast_report.json` (`ops/test_design_system.py`) |
| Design System Aurora v1 (`design/aurora-ds/`) | VERIFIED_REAL no cliente novo (testes de contraste e capturas) · painel de administração: temas claro e escuro, testes de interface iguais à base (30/30, 11/11), aguarda revisão do Core | `docs/universal/AURORA_DESIGN_SYSTEM.md` |
| Cliente existente `apps/aurora-chat` (ConstruPilot) | não alterado | — |
| Projetos, organização de ficheiros, multimodalidade no chat, artefactos, pré-visualização de aplicações | MISSING | — |
| Pesquisa online com fontes | BLOCKED (decisão de segurança: `search.web` desativado) | Exige política de rede, proteção SSRF e defesa contra prompt injection antes de qualquer ativação |
| Autenticação de utilizadores (registo, login, MFA) | MISSING | A API usa chaves por aparelho |

## Outras linhas — citadas onde estão (não copiadas)

| Componente | Linha | Estado | Evidência |
|---|---|---|---|
| Motores ConstruPilot (`cp_engines`), modo BTP, leitores de ficheiros, APS | integração / PR #3 | VERIFIED_SIMULATED (testes unitários 91 + 6 + 14 + 8 OK aqui) | `evidence/baseline/` |
| Motores Construction 360, leitores DXF e IFC | PR #2 e `claude/zealous-hawking-hiq6uw` | VERIFIED_SIMULATED; o leitor IFC foi verificado contra o núcleo do IfcOpenShell em ficheiros reais do Revit | `docs/construction-360/plans/IFC_DWG_PDF.md` nesse ramo |
| Catálogo de licenças e portão de licenças | PR #1 / `claude/omega-registries` | VERIFIED_SIMULATED | nesses ramos |
| Guardian, Phoenix, Unified API, workers | main / integração | ensaio de clone OK; testes de pilha não executáveis num clone (ver `AURORA_CURRENT_STATE.md`) | — |
| Laboratório rc575 (`experimental/rc575`) | main | não executado nesta sessão | — |

## Módulos da missão sem código nesta linha

Imagem, cinema/vídeo, voz TTS, música, 3D, Build, Documents (geração no chat), plataforma pública, faturação: **MISSING**. Candidatos, licenças e ordem: `AURORA_MULTIMODAL_PLAN.md`.

Geração DOCX/XLSX/PPTX: **motor apenas**.
- `aurora_unified/office_writer.py`, a partir de uma especificação JSON validada.
- Sem fórmulas, hiperligações, imagens nem relações externas; saída determinística.
- Lido de volta com o leitor próprio, openpyxl, python-docx, python-pptx e LibreOffice (PPTX→PDF).
- **Abertura no Microsoft Office não verificada.**
- Sem rota na API.

Agentes: **preparados, não verificados**.
- `aurora_unified/agent.py`: ciclo com uma ação JSON por turno, ferramentas determinísticas numa lista fechada (exact.eval, science.eval, construction.calc sem motores DTU, table.analyze só em ficheiros do próprio dono) e a mesma autorização das rotas diretas (`authz.Policy`).
- Orçamentos de passos, tokens, tempo total e tempo por ferramenta; deteção de chamadas repetidas; estados nomeados, sem resultados inventados.
- Excluídos de propósito, com teste: pesquisa web, execução de código, memória e qualquer operação fora da lista.
- Testes de canalização com modelo falso (`tests/test_agent.py`, 12 OK): não medem inteligência.
- **Medido com inferência real em CPU (protocolo agent-v1.2, `ops/bench/agent/PROTOCOL.md`).** Na calibração, a linha de base deu 11/30. Depois de corrigir os defeitos de formato e de reescrever a descrição da ferramenta, o agente chegou a 23/30, contra 25/30 do simples. **No held-out, corrido uma vez, o agente acertou 20/30 e o simples 23/30 (McNemar p = 0,55): o agente não é melhor.** No held-out, 9 das 10 falhas do agente são de formulação do modelo. 2 das 7 falhas do simples são artefactos do avaliador e foram divulgadas sem alterar o avaliador. Mediana de 14 s contra 49 s. Evidência em `evidence/agent/`.
- Sem rota, sem ligação ao chat e nunca escolhido pelo Auto até haver um conjunto de tarefas com oráculos determinísticos e a comparação emparelhada com o modelo simples.

Execução de código do produto: **preparada, não verificada**.
- `aurora_unified/code_exec.py` e a operação do worker `code.run`, com classe e lock próprios (uma execução de cada vez).
- Valida o pedido e recusa se a sandbox não estiver configurada (`AUA_CODE_SANDBOX`) ou se falhar uma sonda funcional. A sonda corre um canário dentro da sandbox e exige: uid exterior diferente de 0, só loopback, sem ligação de saída e caminhos protegidos invisíveis.
- Testes de canalização com executor falso (`tests/test_code_exec.py`, 10 OK): **não são evidência de isolamento**.
- Isolamento real **só neste contentor Linux** (2026-12-09, `CODE_SANDBOX_TEST=ops/bench/sandbox.py`): `test_code_exec` 17 testes, 16 OK e 1 ignorado de propósito (o caso "sem sandbox"). Os 7 testes RealSandbox passaram: sonda, sem rede, ambiente sem segredos, repositório e dados invisíveis, teto de memória e timeout que mata o processo. `ops/bench/test_sandbox.py`: 14 OK. Não verificado no Acer nem em WSL2.
- **Backend WASI** (`ops/sandbox_wasi/sandbox_wasi.py`, 2026-12-09): o CPython 3.12 para WASI corre no wasmtime 51, num processo filho.
  - Sem diretórios pré-abertos e sem API de sockets.
  - Ambiente vazio.
  - Limites de memória wasm, combustível, época e saída (64 KB).
  - O processo filho é morto à força no timeout.
  - As verificações do canário para WASI (`WASI_CHECKS`) são definidas pelo `code_exec`, não pelo backend.
  - **Neste contentor Linux:** os 7 testes RealSandbox passam através do `code_exec`. O backend de namespaces continua também a passar os 7.
  - **Não verificado em Windows/Acer:** o script `setup_wasi_runtime.ps1` não foi executado.
  - Desligado por defeito: só com `AUA_CODE_SANDBOX`.
  - REVIEW_PENDING.
- Windows (Acer) sem WASI: indisponível. As opções e requisitos estão em `proposals/CODE_EXECUTION.md`; decisão do proprietário.
- Sem rota na API nem ligação ao chat.

STT (voz para texto): **motor apenas**.
- Operação do worker `audio.transcribe`, só no contentor de desenvolvimento.
- Sem rota na API nem scope.
- WER medida em pt-BR (FLEURS dev, 386 gravações de 147 frases): **10,1 % (IC 95 % 6,4–16,5 %)**; CER 4,0 %. Medido com faster-whisper-small int8, inferência real em CPU. Não mede pt-PT.
- Evidência: `evidence/speech/`.
- Instalar no Acer exige autorização.
Não há implementação nem modelo instalado. O que existe noutros ramos (por exemplo, `images/analyze`, a leitura de documentos ou o OCR) é análise, não geração.
