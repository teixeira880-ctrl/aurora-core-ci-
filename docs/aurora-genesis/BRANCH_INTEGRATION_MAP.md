# Mapa de integração — `integration/aurora-genesis-1.0`

Estado em 11/12/2026. O ramo é isolado: nada foi enviado para o `main` nem para os ramos dos colaboradores, e não houve force-push.

## Estratégia (consulta ao Advisor antes de integrar; o parecer independente formal está PENDENTE)
- Primeiro pai: `origin/producao/2026-12-11` (`bbbf1bc`), que é a linha que está em produção.
- As outras linhas entram por merges `--no-ff`. Não há cherry-pick, squash nem rebase, para que o histórico de todos os autores se mantenha.
- Os conflitos foram resolvidos por **união**: nada de nenhum lado foi descartado.
- Correu uma regressão antes da primeira integração e outra depois de cada uma (`ops`, Unified, bancos e ensaio de clone), com duas exceções: depois do `kaggle-lab`, que só trouxe documentos, correu só a suíte do laboratório; depois do `72db360`, que só trouxe ficheiros do cliente, não ficou registo de regressão própria (coberto pela regressão completa em `af89250`). O Gate B e a linha de base completa correram em `36bfe47`, `66fee1a` e `af89250`.
- Para reverter: cada merge é um commit próprio (`git revert -m 1 <merge>`). **Isto não foi testado.** Também não é independente para todas as linhas: o `cerebro-qwen38` está contido no `aurora-intelligence`, por isso os dois merges não se revertem separadamente.

## As duas linhas
O ancestral comum das linhas de produção e de inteligência é `4b4b53b` (08/12/2026, "GPU alugada para medir").
- **Produção** (`producao/2026-12-11`, PR #3 `review/auditoria-construction-2026-12-04`): 100 commits desde o ancestral. Inclui a GPU Scaleway, a app Android/web 1.19.0, voz, vídeo, imagem, 3D, DWG local, visão, agente do telemóvel e treino.
- **Inteligência** (`claude/aurora-intelligence`): 135 commits desde o ancestral. Inclui as correções F01/F02/F03, contas, conversas, streaming, router, memória semântica, bancos de avaliação, sandbox Linux/WASI, Reasoning Engine (rejeitado) e documentação `docs/universal`.
- Ficheiros alterados nos dois lados desde o ancestral: **5** (`aurora_unified/app.py`, `config.py`, `core_client.py`, `orchestrator.py`, `server/main.py`). Houve conflitos textuais em 2.

## Sequência (primeiro pai)
| Commit | O que entrou | Conflitos e resolução | Regressão depois |
|---|---|---|---|
| `bbbf1bc` | base: produção 11/12 | — | linha de base: ver `INTELLIGENCE_BENCHMARK.md` › Regressão |
| `71584ab` | `review/auditoria-construction-2026-12-04` (+5: voz StyleTTS2) | nenhum | igual à base |
| `16d9a1d` | `claude/cerebro-qwen38` (= `claude/integration-prs` + 3; PRs #1, #3 e #4 integrados nessa linha) | `app.py`: o envoltório de voz e extras da produção passa a correr por cima do caminho F03 `_prepare_run`; o `Run` dos extras recebe a `Policy` da chave. `orchestrator.Run.chat`: os modelos híbridos da produção (`aurora-raciocinio`, `aurora-longa`) passam por `policy.pick_model`. `authz.UPSTREAM_ALIAS`: esses dois modelos são upstreams internos de `aurora-pro` | Unified 156 OK depois de `6843c49` |
| `6843c49` | teste de cobertura de rotas conhece as rotas de vídeo da produção | exceção documentada para o URL de capacidade `/content` | — |
| `f5677a7` | `claude/aurora-intelligence` | imports (extras + accounts); conjunto público do teste F03 (rotas de vídeo + rotas self-service de contas) | Unified 305 OK |
| `d09994d` | teste OCR do laboratório alinhado com `0f20201` da produção (timeout 30 s) | — | lab 97 com `.runtime` provisionado (num clone limpo: 89, 31 erros), 1 erro de ambiente (`cv2`) |
| `e6fa560` | `claude/zealous-hawking-hiq6uw` (contém `construction-360`, `omega-phase4`, `omega-registries`, `omega-ceramic-tiling`) | nenhum | Unified 551 OK |
| `75300ba` | `research/kaggle-lab` (só documentos do laboratório) | nenhum | lab igual |
| `36bfe47` | pesquisa web atrás de flags do operador (desligadas por defeito); isolamento do teste 3D | — | extras 29 OK |
| `66fee1a` | quota diária sem TOCTOU; manifesto de integridade regenerado | — | Unified 552 OK; Gate B OK |
| `f6f9f5f` | documentação desta pasta | — | — |
| `72db360` | `review/auditoria-construction-2026-12-04` +2 (app 1.19.1, instalador Windows 1.19.0; chegaram durante o lote) | nenhum (só ficheiros do cliente) | sem regressão própria registada; coberto por `af89250` |
| `af89250` | extras não engolem recusas de autorização; `/v1/tasks` aceita pedidos de extras como `/v1/aurora/run` | — | Unified 554 OK, extras 31 OK, Gate B OK, linha de base OK, pytest 33 OK (`evidence/regress_af89250/`) |

## Ramos já contidos no Genesis
Contidos em `af89250`, verificado com `git rev-list --count HEAD..<ramo>` = 0 com `git ls-remote --heads origin` às 12:18 UTC de 11/12 (20 ramos, todos ancestrais de HEAD):
- `main`
- `specialization/construction-lab`
- `integration/aurora-unified-1.0`
- `claude/aurora-universal`
- `claude/integration-prs`
- `claude/gate-b-closure`
- `engineering/project-absolute-phase2`
- `audit/project-absolute`
- `docs/collaborator-onboarding-2026-12-08`
- `claude/zealous-hawking-hiq6uw`
- `claude/construction-360`
- os três ramos `claude/omega-*`
- `research/kaggle-lab`
- `review/auditoria-construction-2026-12-04`
- `claude/cerebro-qwen38`
- `claude/aurora-intelligence`
- `producao/2026-12-11`

## Pull requests abertos (não alterados)
| PR | Autor | Ramo → base | Estado |
|---|---|---|---|
| #1 | angelocunha95-cell | `claude/gate-b-closure` → `main` | aberto |
| #2 | angelocunha95-cell | `claude/construction-360` → `specialization/construction-lab` | rascunho |
| #3 | teixeira880-ctrl | `review/auditoria-construction-2026-12-04` → `main` | aberto |
| #4 | angelocunha95-cell | `docs/collaborator-onboarding-2026-12-08` → `main` | aberto |
| #5 | teixeira880-ctrl | `claude/cerebro-qwen38` → `claude/integration-prs` | rascunho |

O executor não fez push para os ramos #3 e #5 nem alterou nenhum PR. Nenhum PR novo foi criado.

## Conflitos semânticos para resolução conjunta
1. **Fonte de verdade do código em produção.** `producao-gpu/opt-aurora-core/` (cópia do servidor às 03:44 de 11/12) **não coincide** com `aurora_unified/` do próprio ramo de produção: 133 entradas diferentes. A divergência vai nos dois sentidos:
   - o servidor tem Whisper em GPU e a identificação de voz (`_vozid`) que o ramo não tem;
   - o ramo tem o Synthesia que o servidor não tem.

   Nenhum ramo reproduz exatamente o servidor. O Genesis integra `aurora_unified/` e deixa a cópia intacta.
2. **Pesquisa web: duas instruções em conflito.** A produção liga-a por pedido (`options.web`, SearXNG, com recurso ao DuckDuckGo). A instrução dada ao executor nesta linha é mantê-la desligada. O executor não sabe o que foi combinado com o colaborador da produção. No Genesis fica atrás de `AURORA_WEB_SEARCH` e `AURORA_WEB_DDG`, ambas desligadas por defeito, até o proprietário decidir. Um deploy do Genesis desliga a pesquisa web, salvo se `AURORA_WEB_SEARCH=1` for definido. O ramo de produção não foi alterado.
3. **Integridade.** O manifesto `ops/integrity_manifest.sha256` é verificado pelo instalador e pelo atualizador do Windows (`ops/INSTALL_AURORA.ps1`, `ops/APPLY_UPDATE.ps1`). O `docs/ARCHITECTURE.md` diz que corresponde ao snapshot importado.
   - A linha de inteligência regenerava-o a cada alteração.
   - A linha de produção nunca o atualizou, e falhava em 7 ficheiros.

   No Genesis foi regenerado (mesmos 120 caminhos): **atesta a árvore Genesis, não o snapshot original**. As alterações integradas aguardam revisão.
