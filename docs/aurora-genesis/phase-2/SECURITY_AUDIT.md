# Auditoria de segurança, privacidade e resiliência: fases C e I

Os testes citados correm sem modelo nem servidor; a sua classe é **IMPLEMENTED com testes negativos**. Cada proteção nova tem uma execução "a vermelho" no código anterior (`ee1a5ba`), que prova que o teste deteta a falta da proteção.

## 1. Autorização central de capacidades (S10, S7 parcial)
| Requisito | Implementação | Teste | Vermelho em `ee1a5ba` |
|---|---|---|---|
| Os extras (vídeo, 3D, imagem, geração de vídeo e imagem, web, agente, voz) respeitam os scopes, motores e modelos da chave | `authz.Policy.require_extra`, `STEP_RULES`, `aua_defs.ENGINES` | `test_p2_s10_extras` (7) | 18 falhas + 1 erro (`evidence/s10_red_ee1a5ba.txt`) |
| Recusa **antes** de qualquer efeito (nenhum motor chamado, nada em fila) | `extras.authorize` em `create_task` e no `_orchestrate` | idem + `test_p2_ceo_guards` (`hits == []`) | idem |
| Voz (`voz`, `falar`) exige o motor `voice` | `app._orchestrate`, `create_task` | `test_p2_s10_extras` | idem |
| Ficheiros anexos no chat com visão exigem o passo `readfile` e o scope do tipo (`documents`/`plans`), como em `/v1/aurora/run` | `visao_chat._autoriza_leitura`, `app._vision_chat` | `test_p2_s11_vision.test_attached_file_needs_…` | falha antes da correção (`evidence/d1_red_22e7fc7.txt`): achado **F2-D1** |
| Passos que terminam no modelo de conversa exigem `aurora-fast` ou `aurora-pro` | `authz.require_extra` (`CHAT_STEPS`) | `test_p2_s10_extras.test_chat_steps_need_a_chat_model` | mutação: sem a verificação, o teste falha (lacuna **F2-T1** fechada) |
| Pedidos que rebentam contam para a quota | `Guard`: `ledger.record` no `finally` | `test_p2_review_fixes` | 2 falhas (`evidence/review_fixes_red_ee1a5ba.txt`) |
| Concorrência por chave (`max_conc`), quotas diárias, revogação | já existentes (Gate B) | `admin_keys` 94/94, `admin_persist` 10/10 | Phase I |
| Isolamento por dono (ficheiros, conversas, tarefas, memória) | `filestore`, `conversations`, `tasks`, `worker` | testes Unified (596 OK) | Phase I |

**Não implementado:**
- **S7**, custo em segundos de GPU no ledger, para limites financeiros por plano. Sem custo medido, um limite em euros seria inventado.
- `max_conc` não se aplica a tarefas já a correr; o limite de 4 tarefas abertas por dono aplica-se.

## 2. Nenhuma chamada direta ao Ollama (S11)
- A visão no chat e os extras de imagem passam por `core_client.call_sync` → Core → Guardian, com o modelo `aurora-vision` e o F03.
- Teste estático em `test_p2_s11_vision`: nenhum `/api/(chat|generate|embed)`, `11434` ou `OLLAMA_URL` fora de `control.py`.
  - No código antigo, o teste aponta `extras.py:16`, `extras.py:87` e `visao_chat.py:137` (`evidence/s11_red_ee1a5ba.txt`).
- O corpo da imagem é reduzido (1600 → 1024 → 640 px) para caber nos 2 MB do Guardian. Acima disso a resposta é 413, nunca contorno.
- `/v1/responses` com imagens devolve 400 `unsupported`, sem caminho alternativo.

## 3. Pesquisa web (fase E)
Módulo `websearch.py`, desligado por omissão. Teste `test_p2_websearch`: 14 OK.
- **PII (parcial):** e-mail, IBAN, cartão, telefones em formato internacional ou de 9 algarismos seguidos, NIF, URLs com credenciais e segredos são retirados da pergunta antes de sair; a pergunta fica limitada a 300 caracteres. **Não** são retirados: nomes, moradas, códigos postais, telefones com espaços em formato nacional, datas de nascimento e termos de saúde (revisão, F2-D5). Por isso a pesquisa não pode ser ligada para utilizadores sem uma camada adicional ou aviso explícito.
- **SSRF:** os URLs dos resultados são limpos (credenciais retiradas) mas **não são abertos** pela Aurora; `public_url` (verificação por DNS) existe e está testada, mas ainda não tem chamador (revisão, F2-D6). Terá de ser usada antes de qualquer funcionalidade que abra páginas.
- **Injeção:** o texto das fontes é saneado e delimitado com `<resultados>`.
- **Limites e cache:** 10 pedidos/min por cliente, 60/min no total e 2000/dia; cache só em memória durante 15 min.
- **Verificações:** confirmação de citações e deteção heurística de contradições.

## 4. Achados das revisões
Identificadores: **F1-** para a revisão da fase I e **F2-** para a revisão da fase II.

Corrigidos depois da revisão da fase II:
- **F2-D1**: ficheiros no chat com visão sem scope.
- **F2-D2**: ciclo noturno falhava aberto.
- **F2-D3**: `promover.sh` sem leitura nem verificação.
- **F2-D4**: aprovação não ligada à candidata.
- **F2-D8**: voz biométrica recusada só depois da transcrição.
- **F2-D9**: DWG pedia `documents` em vez de `plans`.
- **F2-D10**: perfil desconhecido abria; MMAudio não seguia o perfil.
- **F2-D12**: contagem da matriz de diferenças.
- **F2-T1**: lacuna de teste.

Testes: `test_p2_s11_vision`, `ops/noturno/test_aprovacao` (8; 4 falhas e 2 erros nos scripts anteriores, `evidence/noturno_d2_d4_red_22e7fc7.txt`), `test_p2_ceo_guards`, `test_p2_s10_extras`.

Corrigidos só na documentação: **F2-D5** e **F2-D6**. O F2-D5 é de gravidade média e **continua aberto no código**: a pesquisa não pode ser ligada sem resolver a PII (afirmações exageradas sobre PII e SSRF, §3).

Ainda abertos:

| Id | Descrição | Risco | Proposta |
|---|---|---|---|
| F2-D7 | com a web desligada, um pedido `web:true` é respondido pelo modelo sem aviso de que não houve pesquisa | baixo | acrescentar uma nota "sem pesquisa na internet" à resposta |
| F2-D11 | o passo `image` pode chamar o modelo de conversa depois da visão sem ter verificado o modelo de conversa à partida | baixo (recusa tardia, sem execução não autorizada do modelo de conversa) | juntar `image` às verificações de modelo de conversa quando houver pergunta |
| F2-T2 | o `WEB_ON` em `voice_in` é redundante com `route()` e não tem teste próprio | informativo | — |
| F1-D2 | o plano do orquestrador conta 24 mil caracteres, mas a execução usa o modo de 64k | médio: respostas truncadas ou custo inesperado | alinhar os dois limites com um teste; não feito por depender da configuração da produção (`MAX_CONTEXT_CHARS=200000`) |
| F1-V1 | `GET /v1/aurora/videos/{id}/content` sem chave e sem limite de pedidos | baixo: o id tem 128 bits aleatórios e vale 24 h; a sondagem só devolve 404 | limite por IP na frente (proxy) ou URL assinado com prazo |
| F1-P1 | quotas, `_inflight` e limites web vivem por processo | médio com mais de um processo do Gateway | mover para armazenamento partilhado antes de escalar horizontalmente (`INFRASTRUCTURE_COSTS.md`) |
| G1 | `producao-gpu/` é uma fotografia sem as correções da fase II | alto enquanto a produção não migrar: S10 e S11 continuam abertos **em produção** | `DEPLOYMENT_PLAN.md` |
| N1 | o ciclo noturno do servidor troca o modelo sem aprovação | alto (decisão 7) | parar o temporizador; instalar `ops/noturno` da fase II |

## 5. Privacidade (RGPD) e AI Act
Documentação de trabalho, **sem validação jurídica**. Não se declara conformidade certificada.

**Dados tratados:**
- contas: utilizador e hash scrypt;
- conversas, ficheiros e memória por dono;
- áudio, transcrito; se foi enviado como ficheiro, fica no armazenamento de ficheiros do dono até ser apagado;
- impressão de voz, só com `inscrever_voz`, e bloqueada no perfil comercial;
- perguntas de pesquisa, com a PII parcialmente retirada (ver §3), quando a web estiver ligada.

**Direitos:**
- já existem a exportação e a eliminação de conversas (`/v1/conversations/{id}/export`, `DELETE`);
- **faltam** a eliminação da conta com todos os dados e a exportação global.

**Biometria (art. 9.º):** exige consentimento explícito, avaliação de impacto (AIPD) e base legal. Fora da beta.

**AI Act:**
- assistente de uso geral que usa modelos de terceiros;
- obrigações de transparência: indicar que é IA e marcar o conteúdo gerado (imagem, vídeo, voz);
- a marcação de conteúdo sintético **não está implementada**;
- a proveniência dos dados de treino dos modelos fica como ponto legal em aberto.

**Retenção:** não há política escrita de prazos para conversas e ficheiros. A decisão é do proprietário.

## 6. Resiliência
- Rollback ensaiado ao nível dos dados (`ROLLBACK_PLAN.md`).
- **Falta:** teste de restauro de cópias, monitorização com alertas, plano de recuperação com tempos medidos. Nenhum destes existe com evidência.
