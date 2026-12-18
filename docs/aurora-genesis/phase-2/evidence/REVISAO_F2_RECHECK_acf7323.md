# Nova verificação do revisor (`22e7fc7..acf7323`)

Feita pelo mesmo agente revisor, só de leitura, que fez a revisão de `22e7fc7`. Classificação: **não independente** (ver `../FINAL_VERDICT.md`). Toda a evidência foi simulada (componentes falsos); nenhum modelo correu.

## Resultado
- **Todas as correções alegadas se confirmam.** Não foi encontrado nenhum defeito novo, e `FINAL_VERDICT`, `EXECUTIVE_SUMMARY` e `SECURITY_AUDIT` não exageram.
- **Suites em `acf7323`:** unified 604 OK (8 ignorados por ambiente, nenhum novo); suites p2 50 OK; `ops/noturno/test_aprovacao` 8 OK; `ops/fase0` 15 OK.

| Item | Estado | Evidência |
|---|---|---|
| F2-D1 | corrigido | Matriz de sondas em `/v1/chat/completions` e `/v1/messages`. Uma chave chat+vision recebe 403, sem nada enviado ao modelo, para txt, dxf, pdf, csv, `document` da Anthropic e texto escondido em `image_url`. Com `documents`: txt passa, dxf continua recusado (exige `plans`). Com motores limitados a `chat,image`: `engine_not_allowed`. As mutações põem os testes a falhar. |
| F2-D2 | corrigido | `decisao.sh` é carregado antes da troca e o ciclo sai com erro se faltar. `decisao_final` repõe sempre a anterior. Um SIGTERM depois da troca repõe a anterior (rc 143). |
| F2-D3 | corrigido | Sem impressão: rc 1. Impressão errada ou ausente do relatório: rc 4, nada trocado. Falha no `rm`: rc 5, sem aprovação registada. Falha no `cp`: rc 6, anterior reposta. Impressão certa: troca, verificação e registo. |
| F2-D4 | corrigido | O ciclo não lê nenhum ficheiro de aprovação. A promoção fica ligada à impressão sha256 da candidata, que tem de constar no relatório dessa noite. |
| F2-D8 | corrigido | 403 sem chamada à transcrição; a mutação põe os testes a falhar. |
| F2-D9 | corrigido | `READ_SCOPE["dwg"]="plans"`; a mutação põe os testes a falhar. |
| F2-D10 | corrigido no código | Só tem efeito no serviço de vídeo com o drop-in instalado. Os documentos dizem-no. |
| F2-D12 | corrigido | 42 ficheiros diferentes, a mesma contagem do revisor. |
| F2-T1 | corrigido | Sem a verificação do modelo de conversa, 4 testes falham. |
| vozid em `asyncio.to_thread` | OK | |
| `ops/fase0/test_exame.py` | aceitável | Verificação mais forte e não ignorada. |

**Continuam abertos, como os documentos indicam:** F2-D5, F2-D6 (corrigido só na documentação), F2-D7, F2-D11 e F2-T2.

## Notas residuais (todas baixas)
- **Teste em falta no PDF.** A verificação do PDF no chat com visão não tinha teste. Foi acrescentado depois desta verificação: `test_attached_pdf_needs_the_documents_scope`, que falha se a verificação for retirada.
- **`visao_chat.POLICY` deixa passar por omissão.** Hoje não há contorno, porque o único chamador a define. Um chamador futuro ficaria aberto.
- **Janela da troca noturna.** Durante a regressão a candidata serve como `aurora-4b`. Um SIGKILL ou um corte de energia nessa janela deixam-na ativa. Se o próprio `cp` de reposição falhar, fica uma indisponibilidade e não uma promoção.
- **Invocação relativa.** O ciclo chamado com caminho relativo sai com erro (fecha em segurança). O systemd usa caminho absoluto.

## Vereditos do revisor depois das correções
- **P2-C:** o S11 passa de NO-GO a **GO ao nível do código** (evidência simulada).
- **Referência oficial:** as duas condições que impôs (F2-D1 e F2-D2) estão cumpridas.
- **Beta pública:** continua **NO-GO**.
