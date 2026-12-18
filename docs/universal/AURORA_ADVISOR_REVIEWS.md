# Revisões do Advisor

A sessão de desenvolvimento tem uma ferramenta "advisor" (um revisor que vê toda a conversa). **Nada na sessão confirma qual modelo responde a essa ferramenta.** Por isso, estas revisões não são registadas como parecer do revisor independente designado na missão. O estado desse requisito é **REVIEW_PENDING**, até o proprietário decidir se esta revisão o satisfaz.

## 2026-12-08 — antes da implementação da Fase 1
Pontos levantados e o que foi feito:
1. A linha de base estava incompleta: só 1 ficheiro de testes correu. Os restantes foram executados e classificados (`AURORA_CURRENT_STATE.md`).
2. Ramo próprio; nada de merge do PR #3; nada de escrita em `review/*`, `integration/*` ou `main`. Cumprido.
3. Ler o diff do PR #3 nos ficheiros partilhados antes de desenhar; código novo em módulos novos. Cumprido: só o `orchestrator.py` mudou no PR #3; `conversations.py` é um módulo novo.
4. Verificar se a ponte Electron permite SSE e se `chat_sse` é streaming real. Verificado: nenhum dos dois; o streaming fica MISSING.
5. Histórico por chave, em árvore, com cancelamento pelas tarefas existentes; testes de isolamento, persistência e cancelamento; inferência real rotulada. Cumprido.
6. Matriz por linha, a partir de execuções, sem copiar componentes de outros ramos. Cumprido.
7. Identidade dos modelos: só papéis nos ficheiros do repositório. Cumprido.
8. Comunicar ao proprietário as autorizações do PR #3 e o gate 1 aberto. Ver `AURORA_NEXT_ACTIONS.md`.
9. Tabelas de concorrentes, modelos e preços só com fontes obtidas. Adiadas.

## Revisão final da Fase 1
Pendente. Registar aqui o resultado quando for feita.

## Ronda 2026-12-08 (ferramenta Advisor; identidade do modelo não confirmada → REVIEW_PENDING)

Constatações e resolução:
- A evidência e2e era anterior ao código. Resolvido: e2e repetido (`runtime_aborted_generation: true`).
- A evidência da interface era anterior às correções do backend. Resolvido: verificação da interface repetida no código atual. A primeira tentativa esgotou o tempo no carregamento a frio do modelo; a segunda passou.
- Uma resposta falhada ou cancelada deixava a conversa presa. Resolvido, com teste.
- Criar e renomear conversas gastava a quota de chat. Resolvido, com teste.
- O contexto não tinha orçamento de caracteres. Resolvido, com teste.
- O modo Engenharia não recebia histórico nem metadados. Resolvido.
- Apagar uma conversa podia deixar texto no WAL. Resolvido: checkpoint após apagar; o teste falha sem ele.
- Faltava regressão do Gateway após a alteração no Guard. Feita na base e no ramo: resultados iguais. A redação sobre a falha 413 e sobre a corrida foi corrigida para não afirmar mais do que a evidência mostra.
- Manifesto de integridade e benchmarks desatualizados. Atualizados.
- A falta de CORS no cliente novo não estava documentada. Ficou documentada (por inspeção do código).
- Pendente: o streaming real de tokens é estrutural. Há uma proposta a rever antes de implementar.

## Decisão do proprietário (2026-12-09), registada sem interpretação

> "8. Fable continua como Advisor e auditor independente. Sonnet continua como Executor."

- A frase atribui papéis. Não confirma que modelo responde à ferramenta "advisor" desta sessão.
- O executor desta sessão está configurado como outro modelo, e não como Sonnet (ver o relatório da sessão).
- O estado continua **REVIEW_PENDING** até o proprietário dizer se a revisão pela ferramenta Advisor cumpre este papel.

### Revisão do plano de identidade visual (ferramenta Advisor)

- Interpretou "Não reutiliza a imagem para ser só aurora" em conjunto com a decisão 1 (a marca comercial é "Aurora"):
  - no chat usa-se o símbolo original com a palavra "Aurora" composta em texto;
  - o logótipo completo "Aurora OS" fica para as superfícies de sistema.
  - Se a intenção for outra, basta trocar um ficheiro.
- Recomendou esta ordem:
  1. cliente, com os tokens e os temas claro e escuro;
  2. painel de administração, depois de comparar com as versões dos PRs e correr os testes de interface;
  3. proposta de streaming, revista antes de escrever código.
- Exigiu verificação do contraste AA dos tokens, testes com `colorScheme` claro e escuro e um pedido de aquecimento antes da verificação da interface. Foi tudo feito.

### Revisão do streaming depois da implementação (2026-12-09, ferramenta Advisor; identidade não confirmada → REVIEW_PENDING)

- **Bloqueios encontrados e corrigidos:**
  1. Um stream interrompido antes do frame `usage` ficava contabilizado com 0 tokens, embora o cliente já tivesse recebido texto. Passa a ser cobrada uma estimativa marcada `usage_estimated`; há um teste para isto.
  2. A nota "não comparável" no benchmark não tinha sido verificada. As respostas tinham comprimentos diferentes; passou a registar-se o débito, que é igual (13,9 contra 12,9 tokens/s).
- **Afirmações que excediam a evidência, corrigidas:**
  3. O Guardian enviava bytes de um frame incompleto antes de o validar. Passou a enviar só frames completos e validados. Há um teste para frames partidos, que falha na versão anterior. A contagem dupla de `failed` foi corrigida.
  4. Faltavam o ensaio de clone, o `dashboard_ui` e o `auth_ui`. Foram executados: rc=0, 30/30 e 11/11. Nenhuma lista de ficheiros enumera o `server/` de forma a deixar de fora `core_stream.py`: o `AURORA.ps1` copia a pasta inteira e o manifesto foi atualizado.
- **Não bloqueante, feito:**
  5. Três cancelamentos seguidos no ensaio real, seguidos de uma geração normal: passa.
- O estado do requisito de revisão independente continua **REVIEW_PENDING**.

### Revisões da integração, dos benchmarks, do router e das contas (2026-12-09, ferramenta Advisor; identidade não confirmada → REVIEW_PENDING)

- **Integração:**
  - Os resultados de `ops`, `dashboard_ui`, `auth_ui` e do clone eram anteriores às últimas correções. A reexecução encontrou 7 erros em testes do PR #3, que foram corrigidos.
  - A origem das credenciais APS/Tigris estava descrita de forma incorreta e foi corrigida no relatório.
- **Sandbox:**
  - Com `unshare -r` executado pelo root do contentor, o "root" da sandbox era o uid 0 real. Confirmou-se: `/proc/sys/kernel/core_pattern` abria para escrita e o `RLIMIT_NPROC` não era aplicado.
  - Corrigido com `setpriv` para o uid 65534 e com testes de fuga novos.
- **Avaliador do HumanEval:**
  - A v1 perdia as funções auxiliares do prompt quando o modelo devolvia a função inteira. Confirmou-se com as soluções de referência: as tarefas 10, 32, 38 e 50 falhavam.
  - O protocolo passou a general-v2, com uma validação nova desse ramo.
- **Runner:** os erros de transporte passaram a ser tentados de novo quando a corrida é retomada, e a corrida para ao fim de 5 erros seguidos.
- **Contas:**
  - limitador de login separado do F01;
  - recusas baratas sem escrita no registo;
  - no máximo 4 hashes em simultâneo;
  - comprimentos verificados antes de qualquer trabalho;
  - consulta de sessão fora do loop de eventos;
  - registo de política que não pode ser rodado para uma chave;
  - `account_unavailable` com `reprovision`.
- **Router:**
  - Regra de decisão registada antes de ver resultados do aurora-pro (commit e56982a).
  - O classificador foi revisto a partir de princípios e medido num conjunto pt-PT. O que deixou de ser cego está documentado em `evidence/bench/CLASSIFIER_NOTES.md`.
- **Decisões do proprietário em aberto:**
  - O limite de falhas por utilizador no login permite a um terceiro atrasar, no máximo uma janela de um minuto, o login de um utilizador conhecido.
  - As rotas `/v1/auth/*` foram acrescentadas à lista explícita de rotas sem escopo no teste F03.
  - Contrato novo do modo Auto: uma chave restrita a `aurora-fast` passa a ser servida por esse modelo em vez de 403.

## Ronda: multimodal, STT e geração de documentos (2026-12-09) — REVIEW_PENDING

Revisão independente pelo Advisor, sem identidade confirmada. Não equivale a uma revisão Fable assinada.

**Pontos acolhidos:**
- Licenças registadas como etiqueta do cartão, separadas do texto lido.
- HunyuanVideo e LTX revistos depois de ler as licenças.
- STT:
  - bootstrap por frase;
  - regra dos números congelada antes de calcular a WER;
  - modelo identificado por sha;
  - classe de lock própria;
  - WAV malformado devolve 422;
  - motor ausente dá erro explícito.
- PyAV: o SBOM e `licenses/` não cobrem x264/x265.

**Por fazer** (Gate B e outras verificações):
- Gate B, testes de UI, ensaio de clone e e2e reais no ramo de inteligência.
- STT através do worker com o modelo real.
- Não bloqueio de `table.analyze` durante uma transcrição.
- Re-temporização do STT com a CPU livre.

## Ronda: held-out, tabela de rotas, memória por embeddings e avaliação do agente (2026-12-09) — REVIEW_PENDING

Revisão independente pela ferramenta Advisor, cuja identidade não está confirmada. Não equivale a uma revisão Fable assinada.

**Alterações que precisam de revisão:**
- `aurora_unified/worker.py`: a recuperação por embeddings, com flag, orçamento e recurso ao método lexical.
- `aurora_unified/conversations.py`: `meta.memory_engine` e os erros da recuperação semântica.
- `aurora_unified/agent.py`: aceita respostas numéricas.
- `.gitignore`: só `data/route_table.json` é versionado.

**Pontos acolhidos:**
- O "caminho do worker" foi testado em processo e não via HTTP: fica dito assim.
- Arranque a frio medido, com um orçamento de embeddings para não perder notas por timeout.
- Notas longas, acima de 512 tokens, não foram medidas.
- Com limiar igual ao piso, a seleção é só por embeddings: corrigido no texto.
- A métrica pré-registada (o objetivo) passa a encabeçar os resultados. O teste emparelhado fica marcado como *post hoc*, e o script foi incluído.
- Protocolo do agente, v1.1: truncagem do plain, `\frac` no avaliador e orçamento de tempo para CPU. A calibração foi reiniciada.
- Teste da tabela gravada: a faixa exata nunca fica em primeiro lugar.
- Held-out corrido numa só passagem; os caminhos de evidência foram reescritos à mão.
- Dependências do embedder adicionadas à auditoria de licenças.

## Ronda: avaliação do agente, calibração e held-out (2026-12-09) — REVIEW_PENDING

Revisão independente pela ferramenta Advisor, cuja identidade não está confirmada.

**Pontos acolhidos:**
- A linha de base negativa ficou registada antes de afinar.
- O diagnóstico foi feito sobre o texto bruto gravado, sem alterar o agente.
- O teto de afinação foi fixado antes de afinar. A 2.ª re-execução não foi usada.
- O held-out correu uma vez, com os hashes congelados verificados.
- As falhas e os artefactos do avaliador no held-out foram analisados sem alterar o avaliador.
- Ficou dito que a subida 11 → 23 inclui a nova descrição da ferramenta.
- Verificado que o orçamento de 900 s não teve efeito.
- Regressão completa no HEAD, com ensaio de clone, porque `data/route_table.json` é o primeiro ficheiro versionado num diretório de runtime.

**Alterações que precisam de revisão:** `aurora_unified/agent.py` (parsing tolerante, `\\n` literal, descrição da ferramenta). O agente não está ligado a nenhuma rota.

## Ronda: Reasoning Engine, protocolo reason-v1/v1.1, WASI e correção do 413 (2026-12-09) — REVIEW_PENDING

O protocolo foi revisto pela ferramenta Advisor **antes da primeira chamada de calibração**. A identidade do revisor não está confirmada.

**Pontos acolhidos na emenda v1.1:**
- congelamento em duas fases;
- regra para alterações do avaliador;
- guarda das faixas do held-out no runner;
- resposta sem linha `RESPOSTA:` conta como errada e também à parte;
- McNemar exato unilateral com perda emparelhada;
- limiar de resultado inconclusivo;
- runtime e RSS registados em cada registo;
- rubrica cega por subagente.

**Alterações que precisam de revisão:**
- `aurora_unified/config.py` e `app.py` (correção do 413): o limite de 102 MB aplica-se só ao multipart de `/v1/files`. Os uploads JSON ficam em 12 MB. É uma mudança de comportamento.
- `aurora_unified/code_exec.py`: aceita um backend WASI, também em Windows, com as verificações do canário definidas pelo próprio `code_exec` (`WASI_CHECKS`). Um backend não-WASI continua a exigir as 4 verificações Linux.
- `aurora_unified/reasoning/*`: experimental. Não está importado por `app.py` nem por `worker.py`.
- `aurora_unified/agent.py`, `worker.py` e `conversations.py` (ronda anterior): sem constatação bloqueante com as funcionalidades desligadas.
- `aurora_unified/code_exec.py`, canário: `except OSError` passou a `except Exception` no teste de ligação de saída. Um guest WASI levanta `AttributeError` (não há `getaddrinfo`). Isto não enfraquece a verificação: o canário só conta como "com rede" quando `connect` retorna com sucesso. O teste `RealSandbox.test_no_network` teve a mesma alteração. A entrada do manifesto de integridade foi regenerada a partir da árvore, o que **não** aprova o conteúdo.
- `ops/bench/reason`, emenda v1.2, depois de uma 2.ª revisão do Advisor na calibração: braço e política primários escolhidos e escritos antes do held-out (`engine` + `tiered_verify`), sonda gsm8k, prompt próprio do agente, agregação do teste primário, guarda da fatia pública, regra para manter a iteração 3.
