# Aurora — registo de desenvolvimento

## 2026-12-08 — Fase 0 (auditoria) e Fase 1, primeiro incremento (chat com histórico)

- Ramo `claude/aurora-universal` criado a partir de `integration/aurora-unified-1.0` (a1f65db). Não houve merge do PR #3 nem escrita em `main`, `integration/*` ou `review/*`.
- Linha de base executada: ver `AURORA_CURRENT_STATE.md`.
- Leitura do PR #3 (só leitura): entre a1f65db e 4b4b53b, dos ficheiros partilhados do servidor só mudou o `orchestrator.py`. Por isso o código novo vive em módulos novos, e o `app.py` recebe apenas uma ligação de poucas linhas.
- Constatações:
  - `chat_sse.py` é SSE com a resposta inteira num só bloco, não streaming de tokens;
  - a ponte Electron (`aurora:request`) devolve respostas completas;
  - as tarefas (`tasks.py`) vivem em memória e o cancelamento fecha a chamada ao Core;
  - os testes `*_test.py` têm caminhos fixos `/home/claude`.
- Implementado:
  - `aurora_unified/conversations.py`: histórico por proprietário, em árvore (editar e regenerar criam ramos), pesquisa, exportação, eliminação real, modos e modo Engenharia pelo orquestrador;
  - `app.py`: registo das rotas, contabilização de tokens para as respostas (as síncronas e as em segundo plano) e normalização dos ids nos registos de utilização;
  - `tests/test_conversations.py`: 12 testes, núcleo simulado;
  - `ops/dev/ollama_llamacpp_adapter.py`: runtime de teste com a forma da API do Ollama, sobre llama-cpp-python, com pesos GGUF reais. Para de gerar quando o cliente desliga;
  - `ops/e2e_conversations_real.py`: ensaio de ponta a ponta com inferência real; todas as verificações passam;
  - `apps/aurora-universal/web`: cliente novo (histórico, pesquisa, modos, editar, regenerar, ramos, cancelar, instruções, exportação); verificado em Chromium com inferência real.
- Correções durante os testes:
  - o estado "geração cancelada" era sobreposto por um pedido não aguardado;
  - o adaptador continuava a gerar depois de o cliente cancelar, o que bloqueava o pedido seguinte. Passou a parar, como o Ollama.

### Revisão do Advisor — correções (2026-12-08)

- Uma resposta falhada ou cancelada já não deixa a conversa presa: o envio seguinte responde à mensagem pendente.
- Criar e renomear conversas deixou de gastar a quota de chat.
- O contexto passou a ter um limite de caracteres. A mensagem mais recente fica sempre incluída.
- O modo Engenharia recebe o histórico recente. Os metadados indicam os motores usados e os tokens do modelo.
- Apagar uma conversa força o checkpoint do WAL. O teste confirma que o texto apagado não fica nos ficheiros. Sem o checkpoint, o teste falha.
- O adaptador expõe `/x/adapter-stats`. O e2e confirma que o cancelamento interrompe a geração no runtime.
- Novo e2e com inferência real: todas as verificações passam (`evidence/e2e_conversations_real_2026-12-08.json`).
- Regressão do Gateway com a pilha descartável do PR #1, na base e neste ramo: parity, phase2 e admin_keys dão resultados iguais (`evidence/regression/`).
- Manifesto de integridade: hash do `app.py` atualizado e `conversations.py` adicionado. Quatro entradas já estavam desatualizadas na base e ficaram como estavam: `config.py`, `file_readers.py`, `files.py` e `orchestrator.py`.

### Identidade visual e Design System v1 (2026-12-09)

- **Decisões do proprietário:**
  - "Aurora" é a marca comercial e "Aurora OS" é o sistema central;
  - haverá um Design System proprietário, com temas claro e escuro e deteção do tema do sistema.
- **Design System:** `design/aurora-ds/aurora-ds.css` é a fonte única dos tokens e dos componentes base.
  - `ops/dev/ds_check.py` verifica o contraste AA e mantém as cópias sincronizadas.
  - `ops/test_design_system.py` testa isso tudo.
- **Cliente `apps/aurora-universal/web`:** reconstruído sobre o Design System, mantendo todos os ids e o comportamento.
  - **Marca:** símbolo oficial ao lado da palavra "Aurora".
  - **Ícones:** sprite SVG próprio.
  - **Tema:** escolha Auto/Claro/Escuro, aplicada antes da primeira pintura.
  - **Telemóvel:** barra de topo compacta e véu por trás da gaveta lateral.
  - **Animações:** respeitam a preferência de movimento reduzido.
  - O logótipo completo "Aurora OS" saiu do cliente.
- **Verificação real:** com inferência real nos temas claro e escuro, todas as verificações passam e não há erros de consola.
  - A primeira tentativa anterior tinha esgotado o tempo porque o modelo estava a frio. Passou a haver um pedido de aquecimento antes.
- **Capturas de layout:** foram feitas com dados de demonstração e servem só para o layout.

### Painel de administração com o Design System (2026-12-09)

- **Alteração:** um único bloco acrescentado ao `dashboard/index.html`, com:
  - os tokens e a tipografia do Design System;
  - o tema claro e a deteção do tema do sistema;
  - o botão "Tema" no cabeçalho;
  - suporte para a preferência de movimento reduzido.
- **Logótipo:** o "Aurora OS" mantém-se intacto.
- **Regressão com Chrome real:** dashboard_ui 30/30 e auth_ui 11/11, antes e depois da alteração (`evidence/regression/dashboard/`).
- **Capturas:** 22 vistas nos dois temas (`evidence/design/dashboard/`).
- **Integridade:** manifesto atualizado.

### Streaming de tokens, de ponta a ponta (2026-12-09) — PARTIAL

- **Core:** rota nova `POST /v1/core/chat/stream` (`server/core_stream.py`), com a mesma chave, os mesmos aliases e o mesmo lugar de inferência. `/v1/chat/completions` não mudou.
  - Prazos para o primeiro token e entre tokens.
  - Erros dentro do stream.
  - Libertação do lugar no fim, num erro ou quando o cliente sai.
- **Guardian:** faixa de streaming só para essa rota.
  - Só reencaminha frames SSE completos e já validados; um frame partido em várias mensagens espera até estar completo.
  - Um frame inválido, ou cortado no fim, termina o stream com `GUARDIAN_STREAM_INVALID` e nunca é enviado.
  - O caminho com buffer não mudou.
  - Testes em processo (`ops/test_guardian_stream.py`): 5/5. A mutação que desliga a validação faz falhar 2. O teste do frame partido falha na versão anterior do Guardian.
- **Gateway:** `stream: true` em `/messages` e `/regenerate`, com os eventos `message.start`, `message.delta`, `message.done` e `error`.
  - A pista do Gateway e o lugar por chave ficam ocupados até o stream fechar.
  - Os tokens são contabilizados a partir do frame `usage`. Se o stream for interrompido antes desse frame e o cliente já tiver recebido texto, é cobrada uma estimativa (cerca de 4 caracteres de contexto por token e um token por delta), marcada `usage_estimated`.
  - Uma resposta interrompida depois do primeiro token fica guardada como `cancelled` ou `failed`, fora do contexto.
  - Testes unitários com núcleo simulado: 8/8.
- **Ensaio real** (`ops/e2e_stream_real.py`): 11/11. Correu com pesos reais em CPU, através do adaptador de desenvolvimento, que não é runtime de produção.
  - Primeiro token em 0,13 s, contra 3,57 s para a resposta inteira.
  - Débito igual: 13,9 tokens/s em streaming, 12,9 tokens/s sem streaming. O total maior em streaming (6,13 s) vem de uma resposta mais longa (85 tokens contra 46) à mesma pergunta, não de custo do streaming.
  - Três cancelamentos seguidos e depois uma geração normal: o semáforo de capacidade do Core fica livre de cada vez.
  - O adaptador contou a interrupção.
  - Com `max_conc=1`, um segundo pedido recebe 429 enquanto o stream está aberto.
- **Cliente:** mostra o texto progressivamente quando o transporte tem `requestStream`; sem ele usa a tarefa em segundo plano.
  - Parar fecha o stream e a resposta parcial aparece marcada como "interrompida — fora do contexto".
  - O rodapé diz que modo está ativo, em vez da frase fixa "sem streaming".
  - Verificação real nos dois temas com uma ponte de teste: texto progressivo (mais de 200 comprimentos crescentes), primeiro texto em cerca de 0,65 s e 0 erros de consola.
  - Caminho sem streaming: também passa.
- **Defeito encontrado no próprio teste e corrigido:** a espera aceitava o desaparecimento do indicador de "a gerar", que acontece logo no primeiro token. Por isso lia "4" a meio de "42.".
- **Regressão, base a1f65db contra o ramo:** resultados iguais. Guardian 14/14, admin_keys 94/94, parity 31/31, phase2 48/49 (a mesma falha 413 já conhecida). Logs em `evidence/regression/stream/`.
- **Depois da revisão, no ramo:** clone rc=0, dashboard_ui 30/30, auth_ui 11/11, Guardian 14/14 (`*_head_r2.log`).
- **Constatação lateral (não corrigida):** `ops/INSTALL_AURORA.ps1` aborta se algum ficheiro não coincidir com `ops/integrity_manifest.sha256`. Na base a1f65db há quatro entradas desatualizadas (`config.py`, `file_readers.py`, `files.py`, `orchestrator.py`). Não as atualizei porque isso validaria alterações que não revi. Precisa de decisão do proprietário.
- **Pendente:**
  - revisão do proprietário do Core e do Guardian;
  - ensaio com Ollama real no Acer, depois de autorizado;
  - ponte nativa com streaming ou decisão de CORS.
