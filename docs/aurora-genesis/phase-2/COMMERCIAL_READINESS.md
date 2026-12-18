# Prontidão comercial: fase F

O ponto de partida é uma auditoria do que já existe; nada foi reconstruído. **Não há cobranças reais nem fornecedor de pagamentos ligado.**

## Contas
| Requisito | Existe? | Onde | Nota |
|---|---|---|---|
| Registo | parcial | `accounts.create_user` | só pelo administrador; não há registo público |
| Login | sim | `POST /v1/auth/login` (limite de falhas F01, concorrência limitada) | IMPLEMENTED, `test_accounts` |
| Recuperação de palavra-passe | **não** | — | exige envio de e-mail (fornecedor por decidir) |
| Verificação de e-mail | **não** | — | idem |
| MFA | **não** | — | proposta: TOTP (RFC 6238) sem serviço externo |
| Sessões | sim | `accounts.login`, `lookup_session`, `/v1/auth/me` | |
| Revogação de sessões | parcial | `logout` (sessão atual); `change_password` revoga as outras | falta a lista "terminar todas as sessões" |
| Eliminação de conta | parcial | `set_disabled` (administrador) | falta a eliminação pelo próprio, com todos os dados (RGPD) |
| Exportação de dados | parcial | `/v1/conversations/{id}/export` | falta a exportação global da conta |

## Produto
| Requisito | Existe? | Onde |
|---|---|---|
| Histórico de conversas | sim | `/v1/conversations` |
| Organização por projetos | **não** | — |
| Memória controlada pelo utilizador | parcial | `/v1/aurora/memory` (worker, por dono); falta interface de ver e apagar |
| Upload de ficheiros | sim | `/v1/files` |
| Gestão de modelos | sim (por chave) | `/v1/models`; F03 |
| Streaming | sim | `/v1/core/chat/stream`, SSE no chat |
| Cancelamento | sim | `DELETE /v1/tasks/{id}` |
| Regeneração | sim | `/v1/conversations/{id}/regenerate` |
| Partilha segura de conversas | **não** | — |
| Interface responsiva | sim (app web) | `apps/aurora-chat/web` |
| Internacionalização | sim (pt, fr, es, en) | app |

## Comercialização
| Requisito | Existe? | Nota |
|---|---|---|
| Planos Free / Plus / Pro / Business | **não** como planos | os limites por chave existem (pedidos, tokens, concorrência, modelos, motores): um plano pode ser um modelo de limites. Falta associar a conta ao plano |
| Subscrições | **não** | |
| Limites e medição de consumo | sim | quotas do Guard, `usage.Store` (agora conta também os pedidos que rebentam) |
| Custo por tarefa (S7) | **não** | depende das medições da fase G |
| Pagamentos em sandbox | **não** | exige escolher um fornecedor e criar uma conta de teste: decisão do proprietário |
| Painel administrativo | parcial | `server/admin_api.py` + `dashboard/index.html` (chaves, auditoria, estado); faltam contas e planos |

## Aplicações
| Plataforma | Estado |
|---|---|
| Web | PARTIALLY_VERIFIED (1.19.0 no porteiro) |
| Android (APK) | PARTIALLY_VERIFIED (`android` 1.1.0) |
| Windows (NSIS, Electron 1.19.0) | PARTIALLY_VERIFIED |
| macOS · Linux | **não empacotados** (o Electron permite; falta configuração e assinatura) |
| iOS | **MISSING** |

## Ordem proposta (sem custos até haver autorização)
1. Eliminação de conta pelo próprio e exportação global: RGPD, sem dependências.
2. MFA TOTP e "terminar todas as sessões".
3. Modelo "plano = conjunto de limites" ligado à conta, com testes, sem pagamentos.
4. Depois da autorização: fornecedor de e-mail (recuperação e verificação) e pagamentos em sandbox.
