# STABLE / DEVELOPMENT — a mesma Aurora, dois canais

**STABLE** = a árvore `C:\AuroraAPI` (portas 8000/8001/8002): o que os clientes usam. **DEVELOPMENT** = ramo Git `develop`, em worktree `C:\AuroraAPI\dev` (portas 8100/8101/8102), com base de chaves, dados, logs e chave do núcleo próprios (nenhuma chave de cliente). Mesmo código, mesmo repositório: não é outra plataforma.

## Garantias (e como são verificadas)
| Requisito | Mecanismo |
|---|---|
| STABLE nunca é alterada diretamente | só `release activate` a muda (`git merge --ff-only`), com aprovação + regressão + backup; alterações diretas (drift) bloqueiam promoções |
| Isolamento de DEV | `AUA_CHANNEL=development` recusa arrancar se `AUA_DATA` estiver fora de `dev/`; portas distintas; a regressão verifica que nenhuma chave de STABLE existe na base de DEV |
| Compatibilidade | `releases/api_contract.json` (rotas, permissões, modelos de STABLE); a regressão falha se DEV remover/alterar uma rota ou permissão, ou perder `aurora-fast`/`aurora-pro` |
| Regressão antes de atualizar | `release regression` testa o commit exato de DEV (reinicia DEV nesse commit): compila, contrato, rotas vivas, 401 sem chave, `/v1/models`, chat com `aurora-fast` e `aurora-pro`, endpoints administrativos não expostos, isolamento |
| Aprovação | `release approve` (ou botão na dashboard, escrevendo o commit); só para o HEAD limpo de DEV com regressão aprovada |
| Backup e rollback | backup verificado (SHA-256) de código + dados antes de ativar e antes de reverter; falha de saúde após ativação → rollback automático; `release rollback [stable-NNNN]` |
| Chaves de clientes | ativar/reverter **não** repõe dados antigos (chaves criadas depois sobrevivem); restauro de dados é manual a partir do backup |
| Clientes sem falta de recursos | DEV: prioridade BELOW_NORMAL, 1 pedido em simultâneo, timeout 30 s, máx. 256 tokens, e **cede à produção**: espera enquanto o gateway STABLE tem pedidos/tarefas (heartbeat), devolvendo 503 se não libertar em 20 s |

## Comandos (em `C:\AuroraAPI`, com o Python do `.venv`)
`python aurora_unified\control.py release init` — 1.ª vez (exige Git: `ops\INIT_GIT_OFFICIAL.ps1`): etiqueta `stable-0001`, ramo/worktree `develop`, contrato.
`release status|history|contract|regression|approve|promote <commit12>|activate <stable-NNNN>|rollback [tag]|backups`
`dev start|stop|status|checkpoint "nota"|checkpoints|restore <dev-cp-…>` (restore cria antes um checkpoint do estado atual).

## Promoção (janela coordenada)
1. Desenvolver em `dev\` → `dev checkpoint` → `release regression` → `release approve`.
2. `release promote <commit12>`: valida aprovação, regressão, árvores limpas e ausência de drift; faz backup. **Não altera nada.**
3. Na janela combinada: `release activate <stable-NNNN>` — backup → merge ff-only → etiqueta → reinício oficial (`AURORA.ps1 restart -Yes`; configurável em `ops/aurora.config.json` → `restart_cmd`) → verificação de saúde → rollback automático se falhar.

## Dashboard (Administração → Versões)
STABLE e DEVELOPMENT (versão, commit, etiqueta, serviços), regressão, aprovação, histórico, checkpoints; permite criar checkpoint, executar regressão e aprovar (escrevendo o commit). Promoção, ativação e rollback **não** estão na dashboard (reiniciam serviços): mostra os comandos.

## Limites honestos
- Testado no contentor, com repositório Git temporário e Ollama simulado; **nada validado em Windows**. A prioridade BELOW_NORMAL (creationflags) não foi exercitada no Windows (no Linux testou-se `nice`).
- O núcleo DEV fala diretamente com o Ollama: a cedência protege o gateway DEV, não pedidos feitos diretamente ao núcleo/Ollama de DEV. CPU/GPU são partilhados: evitar benchmarks pesados em DEV com clientes ativos.
- Controlo de processo, não de permissões do sistema: quem tem acesso ao PC pode alterar ficheiros.
