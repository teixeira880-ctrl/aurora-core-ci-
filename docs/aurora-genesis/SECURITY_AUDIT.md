# Auditoria de segurança — Genesis (Fase I)

Âmbito desta ronda: o código integrado em `integration/aurora-genesis-1.0`. É uma leitura do código com testes automáticos; não é um teste de intrusão. A auditoria anterior da linha de inteligência está em `docs/engineering/phase2/` (F01–F03) e mantém-se válida para esse código.

**Não há segurança absoluta.** O quadro abaixo lista os controlos com evidência e os riscos residuais.

## Controlos com evidência (testes neste contentor)
| Controlo | Onde | Evidência |
|---|---|---|
| Chave verificada antes dos limites de falha; limitador por cliente e por chave (F01) | `app.Guard`, `authlimit.py` | `test_p2_f01_auth`; Gate B `admin_keys` 94/94 |
| Autorização por passo, por modelo e por motor, negada por defeito (F03) | `authz.py`, `orchestrator.execute` | `test_p2_f03_authz` (inclui cobertura de todas as rotas) |
| `/v1/tasks` aceita os mesmos pedidos de extras que `/v1/aurora/run`, sem passar pelo `_prepare_run` | `app.create_task`, `extras.claims` | `ops/test_extras.Claims`; `test_p2_f03_authz.ExtrasPaths` |
| Dentro dos extras, `run.chat` e `run.llm_json` só usam modelos que a chave pode usar, e uma recusa (403) nunca é engolida | `app._orchestrate_run`, `extras.gerar_video`, `extras.gerar_imagem`, `extras.agent_step` | `test_p2_f03_authz.ExtrasPaths`: antes de `af89250`, uma chave sem nenhum modelo de chat autorizado iniciava um vídeo (200); agora recebe 403 e nada chega ao serviço de vídeo. `ops/test_extras.RefusalNotSwallowed` |
| Modelos híbridos da produção sujeitos à lista de modelos da chave | `authz.UPSTREAM_ALIAS` | merge `16d9a1d`; Unified OK |
| Teto de concorrência por chave sem TOCTOU | `app.Guard` | `test_p2_conc_cap` |
| **Quota diária sem TOCTOU (corrigido nesta ronda)** | `app.Guard` | `test_daily_request_quota_holds_under_concurrent_slow_bodies`: sem a correção, 2 pedidos passavam a quota de 1; com ela, 1 |
| Limites de corpo do pedido (413) | `app.upload_limit` | Gate B |
| Guardian no Core | `server/v888_guardian.py` | Gate B `guardian` 14/14; `ops/test_guardian_stream` 5 OK |
| Isolamento entre donos (conversas, ficheiros, memória) | `conversations.py`, `files.py`, worker | testes Unified; e2e CPU da linha de inteligência |
| Execução de código isolada (não ligada ao produto) | `code_exec.py`, `ops/bench/sandbox.py`, `ops/sandbox_wasi` | RealSandbox 7/7 (Linux) e 7/7 (WASI) |
| Pesquisa web desligada por defeito; recurso a terceiros com flag própria | `extras.WEB_ON`, `extras.WEB_DDG` | `ops/test_extras.WebFlags` |
| Texto web tratado como dados: remoção de padrões de injeção nos excertos | `extras.INJ` | `test_web_cites_sources_and_strips_injection` |

## Constatações abertas (por gravidade)
| # | Constatação | Gravidade | Estado |
|---|---|---|---|
| S1 | **Código em produção não reproduzível.** A cópia do servidor (`producao-gpu/opt-aurora-core`) difere do `aurora_unified/` do ramo de produção (133 entradas). Uma auditoria ao ramo não audita o que corre. | Alta | aberta; o proprietário e o colaborador têm de decidir qual é a fonte de verdade |
| S2 | **Agente do telemóvel.** O serviço de acessibilidade lê o ecrã, toca, escreve, envia SMS e WhatsApp e faz chamadas. Há salvaguardas de confirmação (`ad16be7`, `9f7db32`), mas é uma superfície de abuso alta com conteúdo vindo do modelo, que pode ter sido influenciado por injeção de instruções em páginas ou ficheiros. | Alta | aberta; precisa de modelo de ameaças e de testes antes de qualquer beta |
| S3 | **Identificação vocal do dono (ECAPA).** Trata dados biométricos (RGPD art. 9.º). | Alta (jurídica) | aberta; base legal, consentimento explícito e eliminação |
| S4 | **URL de vídeo sem chave.** `GET /v1/aurora/videos/<id>/content` é servido antes do Guard: o id de 128 bits, válido 24 h, é o próprio acesso. Não há limite de pedidos nesse caminho. | Média | documentada como exceção no teste F03; alternativa: URL assinado com expiração curta |
| S5 | **Envio de dados a terceiros.** Autodesk APS (ficheiros RVT/RFA), Synthesia (texto do utilizador, se houver chave) e DuckDuckGo (consultas, desligado no Genesis). | Média | o proprietário tem de autorizar cada um; as políticas de privacidade têm de os mencionar |
| S6 | **Ciclo noturno troca modelos automaticamente** se não houver regressão (`174d13b`). Contraria a regra da missão contra alterações autónomas não supervisionadas aos modelos de produção. | Média | aberta; propor aprovação humana antes da troca |
| S7 | Extras (vídeo, 3D, imagem, web) correm fora do caminho medido: o pedido é contado pelo Guard, mas **o custo de GPU por tarefa não é contabilizado** (só tokens). | Média | aberta; prerrequisito para planos e créditos |
| S8 | O envoltório de voz (`_orchestrate`) transcreve áudio antes da autorização F03 do pedido de texto. A chave precisa do scope `orchestrate`, mas a transcrição não verifica um scope próprio. | Baixa | aberta |
| S9 | Segredos: `git grep` à árvore inteira em `af89250` (padrões `sk-`, `AKIA`, `ghp_`, `hf_`, `xox`, `AIza`, chaves privadas): só as chaves de exemplo da AWS em `ops/test_tigris_store.py`. Li `producao-gpu/etc-aurora/aurora.env.sem-segredos`: as chaves e tokens estão como `***`. As unidades `producao-gpu/systemd/*` não têm `Environment=` com chaves. | Info | verificado |
| S10 | **Os extras não passam pela lista de motores da chave nem por `require_chain`.** Vídeo, 3D, imagem e web correm antes de `_prepare_run`. Uma chave limitada a `engines: ["concrete"]` pode pedir vídeo ou 3D se tiver os scopes `chat` ou `vision`. O 3D, o serviço de vídeo e a visão direta não consultam a política. | Média | aberta; correção proposta: motores próprios em `authz.STEP_RULES` (Fase II) |
| S11 | **Visão no chat instalada por patch.** `ops/visao/aplicar_visao.py` altera o `app.py` no servidor e não no repositório. A rota resultante chama o Ollama diretamente, sem Core nem Guardian e sem a lista de modelos da chave (só verifica o scope `vision`). O patch espera a assinatura antiga de `_core_chat` e **aborta no `app.py` do Genesis**: a funcionalidade não existe no Genesis até ser portada. | Média | aberta; portar como rota normal com F03 e Guardian |

## Não auditado nesta ronda
- As apps Android e Windows (código do cliente).
- O porteiro e as instalações nas GPUs (Scaleway, RunPod).
- A configuração Caddy/HTTPS.
- Os serviços `deploy/*` (vídeo, imagem, voz, 3D) para lá da sua interface com o gateway.
- Dependências: não houve auditoria de CVE nesta ronda.
- RGPD e AI Act: só se identificaram pontos que precisam de validação jurídica (S3, S5 e transparência sobre conteúdo gerado por IA nos vídeos). Isto não é parecer jurídico.
