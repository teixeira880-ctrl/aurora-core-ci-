# Aurora — documento central de coordenação

Fonte única de verdade para **responsabilidades, propriedade de ficheiros, versões e registo de alterações**.
Qualquer sessão que altere algo em `C:\AuroraAPI` acrescenta uma linha ao registo (secção 7) **antes** de editar e fecha-a quando acaba.
Última atualização: 2026-12-02 (sessão oficial). Decisões do utilizador de 2026-12-02 18:53 em vigor.

## 1. Regras absolutas
1. Uma só Aurora oficial. Nada de terceira Aurora, segundo gateway ou implementações duplicadas.
2. Tudo em `127.0.0.1`. Sem Cloudflare Tunnel nem exposição à Internet nesta fase.
3. Nunca versionar chaves, credenciais, documentos de clientes, dados pessoais ou bases de dados privadas. Auditar antes de qualquer remoto.
4. **Não publicar no GitHub sem autorização expressa do utilizador.** O repositório local tem hook `pre-push` que bloqueia.
5. Backup verificável antes de alterar; chaves, configurações e dados existentes preservados.
6. Nada é eliminado antes de paridade funcional verificada; o legado é arquivado, não apagado.
7. Um estado só é AVAILABLE com validação real registada (ledger da Unified). Aprovação em benchmark interno ≠ certificação profissional.

## 2. Sessões e responsabilidades
| Papel | Responsável por | Não toca em |
|---|---|---|
| **Sessão núcleo/Unified** (a "outra sessão") | Correção do núcleo `server/**` e desenvolvimento da Aurora Unified API `aurora_unified/**` | `ops/**`, `docs/**`, `AURORA.ps1`, `VERSION` (pede alterações aqui) |
| **Sessão testes/benchmarks** (independente) | Bateria de testes e benchmarks, relatórios de validação | código do núcleo e da Unified |
| **Sessão oficial** (esta) | `VERSION`, `AURORA.ps1`, `.gitignore`, `ops/**`, `docs/**`; plano e (em janela coordenada) Git, ciclo de vida e versionamento. **Não** desenvolve adaptadores/workers (são da Unified) | `server/**`, `aurora_unified/**`, `experimental/rc575/**` enquanto outra sessão os editar |

> A confirmar pelo utilizador: se "núcleo/Unified" e "testes/benchmarks" são a mesma sessão ou duas; e quem desenvolve `experimental/rc575` (último commit 18:07, alterações por submeter às 18:38). Até haver resposta, `rc575` conta como **propriedade da sessão que o tem editado**, e nenhuma outra o altera.

## 3. Mapa de propriedade de ficheiros
| Caminho | Dono | Estado |
|---|---|---|
| `server/**` | núcleo/Unified | core-fix em curso (ver 7) |
| `aurora_unified/**` | núcleo/Unified | v0.1.0, validada 25/25 no Acer a 18:48 |
| `experimental/rc575/**` | a confirmar (ver nota) | repo Git próprio, 22 commits; passa a subárvore na janela coordenada |
| `gateway/**` | oficial | **LEGADO**, substituído pela Unified; arquivar só após paridade |
| `engines/dwg`, `engines/ifc` | oficial | sem rota; UNAVAILABLE |
| `VERSION`, `AURORA.ps1`, `.gitignore`, `ops/**`, `docs/**` | oficial | novos, ainda não validados no Windows |
| `benchmarks/**`, `reports/**` | testes/benchmarks | — |
| `backups/**` | todos (só acrescentar) | `official/` criado por `AURORA.ps1` |

## 4. Versionamento central
- **`VERSION`** (raiz): versão oficial = `0.9.0-rc0.1` (núcleo v90).
- **`ops/components.json`**: componentes, versão declarada, sondas que leem a versão real nos ficheiros, e que processo/porta lhes corresponde.
- **Identidade verificável** (`.\AURORA.ps1 status` → `reports\official\identity_*.json`): `VERSION`, commit Git e ficheiros alterados, hash de árvore por componente, e por cada processo: PID, hora de arranque e **`stale`** (arrancou antes da última alteração do código em disco → está a servir código antigo).
- **A sessão de testes usa a mesma versão** se o seu relatório incluir esse ficheiro. `.\AURORA.ps1 test` já o junta ao relatório da Unified (`reports\official\test_*.json`).

### Versões observadas (2026-12-02)
| Componente | Declarada | Observada em disco | Nota |
|---|---|---|---|
| Núcleo `server/` | 0.9.0-rc0.1 | `v90_inventory`: 0.9.0-rc0.1; **`main.py` + `/health`: 0.2.0** | `0.2.0` está escrito à mão e nunca mudou desde o backup v888 (1 dez). É identificador desatualizado, não código antigo. |
| Núcleo em execução (PID 26296) | — | `/health` = 0.2.0 | arrancou antes das edições de 18:49 (provável): **a confirmar com `AURORA.ps1 status`** |
| Unified | 0.1.0 | `registry.VERSION` = 0.1.0 | 5 AVAILABLE, 1 EXPERIMENTAL, 16 UNAVAILABLE |
| Motores RC5.x | RC5.9 | `experimental/rc575` | não integrados |
| DWG/IFC | RC4.6/RC4.7 | `engines/` | UNAVAILABLE |

## 5. Pedidos pendentes entre sessões (NÃO aplicados pela sessão oficial)
| # | Para | Pedido | Porquê |
|---|---|---|---|
| P1 | núcleo | `main.py` ler `VERSION` e usá-lo em `FastAPI(version=...)` e no `/health` (`version`, `started_at`; sem caminhos) | acabar com o `0.2.0` desatualizado |
| P2 | núcleo/Unified | `/v1/capabilities` e o ledger registarem `official_version` (e commit, quando existir) | provar que os testes correm a versão oficial |
| P3 | núcleo | avisar quando o `core-fix` estiver pronto para **janela de reinício** | o processo vivo pode estar a servir código anterior |
| P4 | núcleo | indicar com que variáveis de ambiente o núcleo arranca normalmente (`AURORA_RESEARCH_CONTACT`, `AURORA_GUARDIAN_*`) e que Python usa | `AURORA.ps1 start` deve reproduzir o arranque que funciona |
| P6 | núcleo/Unified | dizer como o worker (8002) é iniciado/parado e como é registado no `control.py` (PID/estado), e se `AUA_WORKER_TOKEN`/`AUA_CORE_KEY` são pedidos no `start` | `AURORA.ps1` delega no `control.py` como já faz com o gateway; hoje reconhece o worker mas não o inicia |
| P5 | testes | usar `.\AURORA.ps1 test`/`status` e anexar `identity_*.json`; não correr `control.py rollback` | evidência ligada ao commit e à versão |

## 6. Plano por fases
| Fase | O quê | Quem | Estado |
|---|---|---|---|
| F0 | `VERSION`, `AURORA.ps1`, `.gitignore`, `ops/`, este documento | oficial | **preparado, por validar no Windows** |
| F1 | Git único na raiz + subárvore rc575 + auditoria (`ops\INIT_GIT_OFFICIAL.ps1`) | oficial, **janela coordenada** | plano pronto; nada executado |
| F2 | P1/P2 (versão central no `/health` e no ledger) | núcleo/Unified | pedido |
| F3 | Workers RC5.9 por processo (`.venv-vision`, porta 8002, loopback) atrás da Unified e do Guardian (`rc_pdf`, `rc_pdf_search`, `rc_ocr`, `rc_table`, `rc577_science`; visão). Cada um só AVAILABLE com teste real | **núcleo/Unified** (já em curso: `worker.py` v0.2.0, `worker_client.py`, `orchestrator.py`, `files.py`, observados às 19:02) + testes (validação). A sessão oficial **não** cria adaptadores: só o ciclo de vida e a versão | **em curso (outra sessão)** |
| F4 | Arquivar `gateway/` legado em `archive/` após paridade (a Unified cobre chat, chaves e rate limit) | oficial | não iniciado |
| F5 | Validação completa no Acer com motores e modelos reais | testes | não iniciado |

Política herdada da Unified: PDF/OCR/visão ficam **desligados para chaves remotas** até revisão de segurança (falta isolamento de privilégios para PDFs hostis).

## 7. Registo de alterações
| Data/hora | Sessão | Ficheiros | O quê | Backup |
|---|---|---|---|---|
| 2026-12-02 18:38 | (a identificar) | `experimental/rc575/**` | trabalho multiagente/Studio por submeter (observado) | `backups/pre-consolidation-20261202` (18:29, **anterior**) |
| 2026-12-02 18:44 | núcleo/Unified (observado) | `aurora_unified/**` | criação da Unified v0.1.0 | — |
| 2026-12-02 18:49 | núcleo/Unified (atribuição por confirmar) | `server/main.py`, `core_lab.py`, `v888_guardian.py` | core-fix: `run_inference` em processo (fim da auto-chamada via Guardian), fila justa com envelhecimento | `backups/core-fix-20261202` |
| 2026-12-02 19:02 | núcleo/Unified (observado) | `aurora_unified/worker.py`, `worker_client.py`, `orchestrator.py`, `files.py`, `tests/**` | worker RC5.9 (importa `experimental/rc575` sem copiar; `AUA_RC_DIR` por omissão `experimental/rc575`) | — |
| 2026-12-02 | oficial | **só ficheiros novos**: `VERSION`, `AURORA.ps1`, `.gitignore`, `ops/*`, `docs/*` | pacote F0 | nenhuma alteração a ficheiros existentes |
| 2026-12-02 | oficial | os mesmos (revisão por advisor, antes de qualquer execução) | corrigidos: `function Git` escondia `git.exe`; rollback sobrepunha chaves/estado/ledger; `stop` podia deixar o Acer a meio (agora pré-verifica); backup deixa de comparar ficheiros voláteis; auditoria passa a assinalar documentos/binários; INIT mostra resumo do baseline e exige `-ConfirmStaged` | — |
| 2026-12-02 19:22 | núcleo/Unified | `server/main.py`; `aurora_unified/{app,worker,registry,keystore,control}.py`, `AURORA.ps1`, `{START,STOP,STATUS,TEST,ROLLBACK}_AURORA_UNIFIED.ps1`, `README_AURORA_UNIFIED.md`, `tests/{phase2_test,worker_cancel_test_container}.py`, `docs/{VALIDACAO_FASE2,PENDENTES,PARIDADE_CAPACIDADES}.md` | fase 2b: P1 (versão oficial), lançador interno passa a reencaminhar para o oficial, isolamento por id de chave, cancelamento efetivo (cliente→gateway→núcleo; worker em processo filho morto com a árvore), P2 | os anteriores (`backups/core-fix-20261202`); nada reiniciado |
| 2026-12-02 19:2x | núcleo/Unified (janela autorizada pelo utilizador 19:23) | `ops/components.json` (Unified/worker 0.3.0; sonda do núcleo passa a ler `VERSION`), `AURORA.ps1` (mensagem do worker), `docs/JANELA_INTEGRACAO_RUNBOOK.md` (novo) | itens 3-4 da janela; backups: `/tmp` não; cópias antes de editar | — |
| 2026-12-02 19:4x | núcleo/Unified (pedido urgente do utilizador) | `aurora_unified/control.py`, `aurora_unified/AURORA.ps1`, `aurora_unified/tests/audit_http_calls.py` (novo) | corrigido `http(..., body=)` no teste do worker; guarda de tipo em `http()`; relatório antigo substituído por marcador EM EXECUÇÃO; abort/Ctrl+C gera relatório ABORTED; chaves `selftest*` órfãs revogadas; reencaminhamento null-safe de argumentos. Não tocados: núcleo, motores, gateway, serviços em execução | — |
| 2026-12-04 | executor (ramo `claude/construction-360`, sem integração) | `aurora_unified/{consumption,c360_benchmark,evidence,knowledge}.py` (novos), `capability_catalog.py`, `model_registry.py`, `aua_defs.py`, `omega_pipeline.py`, `orchestrator.py`, `construction_math.py`, `contracts/**`, `knowledge/**`, `tests/test_omega_*`, `docs/construction-360/**` | Construction 360°: ver secção 14 | Git (ramo próprio); nada instalado nem reiniciado |
| 2026-12-04 (Fase II) | executor (ramo `claude/construction-360`; PR #2 rascunho → `specialization/construction-lab`) | `aurora_unified/{measurement_rules,masonry,framing,roof,plans_dxf,c360_flow,knowledge_ingest}.py` (novos), `consumption.py` 0.2.0, `c360_benchmark.py`, `contracts/**`, `knowledge/**`, `tests/test_omega_*`, `docs/construction-360/**` | Fase II: ver secção 14 | Git (ramo próprio); nada instalado no Acer; pesos de avaliação só no contentor |
| 2026-12-04 (Fase III) | executor (ramo `claude/construction-360`; PR #2 cresce, empilhado sobre o PR #1) | `aurora_unified/{engine_kit,earthworks,formwork,rebar,networks,openings_schedule,plans_dxf_analysis,knowledge_store,contributions,model_sizing,c360_flow_v2}.py` (novos); `consumption.py` 0.3.0; `knowledge_ingest.py`; `aua_defs.py` (+"Aurora Engineering"); contratos e testes novos; `docs/construction-360/**` | motores de engenharia, análise DXF, armazém de conhecimento, contribuições profissionais, dimensionamento de modelos, fluxo v2, classificação de licenças | sem backup: ramo git, nada integrado |
| 2026-12-04 | Omega fase II | `docs/aurora-omega/**`, `requirements/**`, `requirements-lab.txt`, `.github/workflows/license-gate.yml`, `docs/INSTALLATION.md`, esta secção | separação das dependências, revisão dos 49 componentes, SBOM 2×2×3, CI executado, reprodução do Gate B | Git (ramo próprio) |
| 2026-12-04 | Omega fase II (ramo `claude/omega-ceramic-tiling`, base `cf610bf`) | **novos** `aurora_unified/tiling.py`, `aurora_unified/contracts/tiling_area_estimate.v1.json`, `aurora_unified/tests/test_omega_tiling.py`, `docs/aurora-omega/evidence/tiling_demo_*.json` | motor experimental de revestimentos, sem rota; precisa da aceitação da sessão núcleo/Unified | Git (ramo próprio) |

## 8. Janela de integração coordenada (checklist)
1. Todas as sessões confirmam que **pararam de escrever** em `C:\AuroraAPI`.
2. `.\AURORA.ps1 status` (veja `DESATUALIZADO`) e `.\AURORA.ps1 update -Yes -BackupOnly`.
3. `.\ops\INIT_GIT_OFFICIAL.ps1` (plano + resumo do que entra no baseline) → rever → `-Execute -ConfirmStaged -OtherSessionsPaused`.
4. `.\AURORA.ps1 restart -Yes -AdoptCore` — **a primeira vez precisa de `-AdoptCore`**, porque o núcleo atual foi iniciado fora do script; sem ele o script aborta antes de parar nada. Confirma portas livres antes de arrancar.
5. `.\AURORA.ps1 test` e arquivar o relatório com a identidade.
6. Registar no ponto 7; as sessões retomam.

## 9. Questões em aberto
- **Janela do Git:** o worker lê `experimental/rc575` por caminho. `INIT_GIT_OFFICIAL.ps1` renomeia essa pasta por instantes e repõe-na; o worker e os testes têm de estar parados.
- Sessões: ver nota da secção 2.
- O núcleo corre com o Python do **sistema** (3.12), não com `.venv`; `AURORA.ps1` reproduz isso (`ops\aurora.config.json`) até haver validação para migrar.
- Linhagem face ao repositório GitHub "Aurora": por confirmar.

## 5b. Respostas da sessão núcleo/Unified aos pedidos da secção 5 (2026-12-02 19:22)
| # | Resposta |
|---|---|
| **P1** | **Feito** em `server/main.py`: `APP_VERSION` lê `C:\AuroraAPI\VERSION` (fallback `unknown`, nunca um valor escrito à mão); usado em `FastAPI(version=…)` e no `/health` (`version`, `started_at`; sem caminhos). Só entra em vigor no próximo reinício. **Atenção ops:** a sonda `main.py FastAPI version` de `ops/components.json` (regex `version="…"`) deixa de encontrar um literal — passe-a a ler `VERSION` ou ao `/health`. |
| **P2** | **Feito** na Unified: `/v1/capabilities` devolve `official_version` e cada entrada do ledger regista `official_version` (lido de `..\VERSION`; commit Git ainda não: depende da janela do Git). `registry.VERSION` passou a **0.3.0** (atualize `declared` de `unified` e `unified-worker` em `ops/components.json`: 0.3.0 / 0.3.0). |
| **P3** | O `core-fix` **está pronto para janela de reinício** (não reiniciei nada). Só ativa no próximo reinício coordenado. Depois do reinício, `GET /v1/guardian/status` (com a chave) deve mostrar `scheduler` e `cancel_on_disconnect`. |
| **P4** | Variáveis: `AURORA_API_KEY` (obrigatória); `AURORA_RESEARCH_CONTACT` (v82–v85, só se esses módulos forem usados); `AURORA_GUARDIAN_MAX_ACTIVE`, `_MAX_QUEUE`, `_MAX_QUEUE_PER`, `_QUEUE_WAIT`, `_AGING`, `_MAX_PROCESSING` (todas opcionais; por omissão 1/6/3/30 s/20 s/200 s). `restart_core()` do `control.py` reaproveita o ambiente do processo antigo. Python do núcleo: o do sistema 3.12 (como no `aurora.config.json`). |
| **P6** | `control.py start` **já inicia** o worker (e o gateway) — a mensagem "Workers RC5.9: ainda não integrados" do `AURORA.ps1` está desatualizada. Ordem: worker (`.venv-vision\Scripts\python.exe worker.py`, 127.0.0.1:8002) → espera pela porta → gateway (`.venv\Scripts\python.exe run_gateway.py`, 127.0.0.1:8001) → verifica que ambos escutam só em loopback (senão aborta e mata os dois). **Segredos:** `AUA_WORKER_TOKEN` é gerado em cada arranque e passado por ambiente só ao worker e ao gateway (nunca em disco); `AUA_CORE_KEY` = `AURORA_API_KEY` do ambiente, só para o gateway (o worker **não** a recebe); sem a variável e sem terminal, `control.py` falha em vez de pedir (o `Ensure-CoreKey` do oficial já a define). **Registo:** PID + hora de criação em `aurora_unified\data\state.json` (`gateway`, `worker`); `stop` mata apenas esses PIDs (árvore). **Logs:** `aurora_unified\logs\{worker,gateway}.out`. Códigos de saída: 0 ok, 1 falha. O `status`/`test` do oficial podem continuar a delegar em `control.py status|test`. O `rollback` do `control.py` revoga todas as chaves e agora exige `--confirm-revoke-all-keys` (não o use; o rollback oficial é o da raiz). |
| P5 | Aceite (aplica-se à sessão de testes). |

## 10. Conclusão da fase 2b (núcleo/Unified)
**CONCLUÍDO — 2026-12-02 19:22** (sessão núcleo/Unified). Nenhum serviço reiniciado; Cloudflare Tunnel não iniciado; `search.web` continua desligado; ConstruPilot e `gateway/` legado intocados.

Ficheiros alterados/criados (todos em `C:\AuroraAPI`):
- Núcleo: `server/main.py` (P1: versão oficial + `started_at`). Anteriores da fase 2 (já registados em 7): `server/v888_guardian.py`, `server/core_lab.py`.
- Unified: `aurora_unified/app.py` (isolamento por id de chave, `delegate_tenants`, cancelamento ao sair o cliente), `worker.py` (v0.3.0: jobs em processo filho, kill da árvore, prazo), `registry.py` (v0.3.0, `official_version`), `keystore.py`, `control.py` (sem prompt interativo, `restore-core` só copia, `rollback` protegido), `README_AURORA_UNIFIED.md`.
- Lançadores internos (agora só reencaminham/ferramentas): `aurora_unified/AURORA.ps1`, `START|STOP|STATUS|TEST|ROLLBACK_AURORA_UNIFIED.ps1`.
- Testes: `aurora_unified/tests/phase2_test.py` (49), `tests/worker_cancel_test_container.py` (novo, 5).
- Documentação: `aurora_unified/docs/VALIDACAO_FASE2.md`, `PENDENTES.md`, `PARIDADE_CAPACIDADES.md`; este ficheiro (secções 5b, 7 e 10).

Testes (contentor Linux; **nada no Windows**): 114 passam (guardian 14, worker 15, phase2 49, parity 31, cancelamento do worker 5); simulados: Ollama/qwen3-vl (stubs), fixtures e carga de cancelamento sintéticas. Detalhe em `aurora_unified/docs/VALIDACAO_FASE2.md`.

Para a sessão de consolidação: (1) o núcleo em execução só ganha P1 e o `core-fix` no próximo reinício coordenado; (2) as 5 entradas AVAILABLE do ledger (build 0.1.0) passam a EXPERIMENTAL no build 0.3.0 até `AURORA.ps1 test` correr no Acer; (3) a ConstruPilot, se usar `X-Aurora-Tenant`, precisa de `keys update <id> delegate_tenants=1`; (4) cancelamento dentro do Ollama e `taskkill /T` por validar no Acer; (5) atualizar `ops/components.json` (sonda do `main.py`, versões 0.3.0) e a mensagem "Workers RC5.9: ainda não integrados".


## 11. Dashboard administrativa + gestão de chaves — PREPARADO (2026-12-02, sessão Unified) — AGUARDA REINÍCIO COORDENADO
Ficheiros: dashboard/index.html (estendido in-place), server/main.py (+headers, +include admin_api), server/admin_api.py (novo, no núcleo), aurora_unified/{aua_defs,usage}.py (novos), {keystore,app,tasks,orchestrator,config}.py, tests/{admin_keys_test,admin_persist_test,dashboard_ui_test}.py, docs/DASHBOARD_ADMIN.md. Backup prévio: backups/dashboard-admin-20261202-pre/.
Nada foi reiniciado. Serviços em execução continuam com o código antigo. Ativação: `C:\AuroraAPI\AURORA.ps1 restart -Yes` (núcleo + gateway). Testes no contentor Linux (Ollama simulado): 94 + 10 (após reinício) + 20 (Chrome real). Windows: por validar. NÃO revogar a chave atual da ConstruPilot; o gateway antigo só aceita `cpk_` — chaves novas `chavedatuaaurora_` só funcionam após o reinício do gateway. Não expor a porta 8000 no túnel.

## 12. STABLE / DEVELOPMENT (pedido de 2026-12-02) — PREPARADO, SEM REINÍCIO
Ficheiros: `aurora_unified/channels.py` (novo), `aua_defs.py`, `config.py`, `lane.py`, `control.py`, `run_gateway.py`, `server/admin_api.py`, `dashboard/index.html`, `aurora_unified/docs/VERSIONS_STABLE_DEV.md`, testes `channels_test.py` e `versions_ui_test.py`. Backup dos originais: `backups/versions-20261202-pre/`.
- Nenhum serviço foi reiniciado. As alterações em `lane.py`/`aua_defs.py`/`run_gateway.py` são inertes em STABLE (canal por defeito = stable; `YIELD_FILE` vazio).
- Pré-requisito: repositório Git (`ops\INIT_GIT_OFFICIAL.ps1`, sessão de consolidação); depois `control.py release init`.
- A vista "Versões" e `/admin/api/versions` só aparecem após o reinício coordenado da secção 11.
- Reinício só na ativação de uma promoção (`release activate`), sempre por `AURORA.ps1 restart -Yes`.

## 13. AUTENTICAÇÃO ADMINISTRATIVA (pedido de 2026-12-02) — PREPARADO, SEM REINÍCIO
Ficheiros: `aurora_unified/admin_auth.py` (novo), `control.py` (`admin status|reset`), `server/admin_api.py`, `dashboard/index.html`, `aurora_unified/docs/ADMIN_AUTH.md`, testes `admin_auth_test.py`, `auth_ui_test.py`. Backup: `backups/auth-20261202-pre/`.
- Ativa-se no mesmo reinício coordenado da secção 11. No arranque do núcleo, se não houver palavra-passe, cria `aurora_unified\data\ADMIN_SETUP_CODE.txt` (código de uso único, local).
- Ao reiniciar via `AURORA.ps1 restart -Yes`, a chave do núcleo (`AURORA_API_KEY`) é pedida de novo: a que for escrita passa a ser a do núcleo E a que o gateway usa (têm de coincidir). Depois de definir a palavra-passe, essa chave deixa de ser usada para entrar na dashboard.

## 14. CONSTRUCTION 360° (2026-12-04, executor; ramo `claude/construction-360`) — EXPERIMENTAL, SEM INTEGRAÇÃO
Âmbito: taxonomia (dados), famílias/riscos partilhados, sistema de conhecimento, vocabulário único de resultados/evidências, motor genérico de consumos, matriz ConstruPilot (inferida do código, só leitura), benchmark semente. Estado por secção: `docs/construction-360/README.md`.
- Não altera `main`, `specialization/construction-lab`, a ConstruPilot nem o Acer. Rota experimental só com `AUA_EXPERIMENTAL_API=1`; `app` não importa os novos módulos (testado).
- Nenhum resultado é `authorised`; nenhuma capacidade é COMMERCIAL.
- **Fase II (2026-12-04)**: regras de medição configuráveis; motores de alvenaria, perfis lineares e coberturas; leitor DXF com seleção manual; fluxo ponta a ponta com confirmação humana; ingestão de conhecimento; benchmark 0.2.0 (27 casos sintéticos); avaliação real de 3 modelos em CPU; tabela de licenças (nenhuma aprovação alterada). Todos os módulos novos estão na lista de isolamento (`app` não os importa).
- **Fase III (2026-12-04)**:
  - motores de movimento de terras, cofragem, armaduras (quantidades), redes e caixilharia/vidro; consumo 0.3.0 com cobertura de placas e rolos;
  - análise DXF (cotas, DIMLFAC, paredes, vãos, associação cota–geometria);
  - armazém de conhecimento persistente (importação manual);
  - contribuições profissionais;
  - candidatos a modelos com licença fixada e dimensionamento de VRAM (sem GPU, sem pesos descarregados);
  - fluxo v2 com confirmação dos elementos e relatório;
  - classificação dos 13 componentes por operação do worker e pelas rotas que a alcançam.
  
  **Dimensionamento estrutural: recusado.** Estado em `docs/construction-360/README.md`.
- **Fase IV (2026-12-04)**:
  - correções no Guard: corrida do limite de concorrência e colisão do limitador de falhas;
  - dependência `opentelemetry-api<1.46`;
  - pypdfium2 em produção, com lock de 23 dependências;
  - acordo de contribuição (rascunho para jurista);
  - proposta automática de atribuição de vãos e SVG de proveniência;
  - fidelidade das citações às fontes no armazém de conhecimento;
  - avaliação real de utilização de ferramentas (CPU);
  - FFmpeg LGPL proposto;
  - documentos ConstruPilot v1 e mapa de motores.

  Estado em `docs/construction-360/README.md`. As correções do `opentelemetry-api` e do limitador foram transferidas para o PR #1 (`eb37cd3`) e o PR #2 foi sincronizado. A correção da corrida de concorrência (`app.py`) foi transferida para o PR #1 com autorização própria (`1b3a841`; evidência em `0e206ea`). Mantém a verificação antecipada e acrescenta a verificação autoritativa sem `await` antes da reserva. O PR #2 foi sincronizado com esse desenho.
- Integração: PR #2 (rascunho) → `specialization/construction-lab`, contém o PR #1 e cresceu com as Fases III e IV. A ordem recomendada é o PR #1 primeiro. Nada fundido.

## 14-B. Programas e ramos (2026-12-04, Omega fase II) — sem merge para `main`
Todos os programas são da mesma Aurora. Não há arquitetura paralela: a Omega acrescenta documentos, catálogo e motores que encaixam nas regras do Project Absolute (`docs/engineering/phase2/WORKLOAD_ISOLATION.md` §3).

| Programa | Ramo (cabeça) | Base | Estado | Dono |
|---|---|---|---|---|
| Project Absolute, auditoria | `audit/project-absolute` (`3a42fe7`) | `main` + 5 | antecessor da fase 2 | Project Absolute |
| Project Absolute, fase 2 | `engineering/project-absolute-phase2` (`cf610bf`) | `main` + 41 (266 ficheiros) | Gate A aprovado com condições; **Gate B a aguardar aprovação** (reprodução pelo mesmo executor, não independente: `docs/aurora-omega/phase2/GATE_B_ANALYSIS.md`) | Project Absolute |
| Aurora Omega (catálogo, licenças, dependências, SBOM, CI) | `claude/zealous-hawking-hiq6uw` | `main` | fase II em curso; só ficheiros em `docs/aurora-omega/**`, `requirements/**`, `.github/workflows/license-gate.yml` e correções pontuais de documentos | Omega |
| Aurora Omega, 1.º incremento (revestimentos cerâmicos) | `claude/omega-ceramic-tiling` | **`cf610bf`** (usa `units.py` do Gate B) | EXPERIMENTAL, sem rota | Omega |
| Construction Intelligence | — | — | **não encontrado** | por confirmar |
| Project Mastery | — | — | **não encontrado** (também assinalado no QUALITY_GATE_B §6.8) | por confirmar |

**Procura feita:** todos os ramos de `aurora-core`; pesquisa de código e de commits no GitHub nas contas acessíveis. Esta pesquisa só cobre os ramos por omissão, e por isso nem o «Project Absolute» aparece nela. O resultado é inconclusivo.

Repositórios candidatos acessíveis, não inspecionados: `teixeira880-ctrl/construpilot.fr_1` (atualizado a 2026-12-04), `angelocunha95-cell/-Aurora-Autonomous-Platform`, `angelocunha95-cell/Aurora`, `angelocunha95-cell/Aurora-OS-Native`. A localização dos dois programas é uma pergunta ao proprietário.

**Conflitos:** `git merge-tree` entre a fase 2 e a Omega não dá conflitos, e não há ficheiros em comum. O ramo do incremento acrescenta apenas `aurora_unified/tiling.py`, `aurora_unified/contracts/`, `aurora_unified/tests/test_omega_tiling.py` e `docs/aurora-omega/evidence/tiling_demo_*.json`, sem alterar nenhum ficheiro existente. `aurora_unified/**` pertence à sessão núcleo/Unified (§3): o motor fica num ramo próprio até essa sessão o aceitar.

**Plano de integração controlado.** Cada passo exige aprovação explícita:
1. Aprovação do Gate B pelo proprietário, com os critérios em `GATE_B_ANALYSIS.md` §4.
2. Merge da fase 2 para `main`, decisão do Project Absolute.
3. Rebase do ramo Omega sobre o novo `main`; o CI `license-gate` corre no PR.
4. Rebase do incremento cerâmico sobre o novo `main`; ligação à rota só na Etapa F, pela receita do §3: `POST /v1/compute/<nome>`, classe `compute` e teste de isolamento.

Nada disto foi executado. Esta sessão **não fez merge** nem alterou `main`.

## 15. Fase III — ramos e ordem de integração (2026-12-04)

Nenhum merge foi feito. `main` e `engineering/project-absolute-phase2` não foram alterados. Nenhum ramo foi eliminado.

| Ordem | Ramo | Base | Conteúdo | Estado |
|---|---|---|---|---|
| 1 | `claude/gate-b-closure` | `cf610bf` | Project Absolute fase 2 + 8 commits de fecho do Gate B | PR #1 em **rascunho**, sem merge |
| 2 | `claude/omega-ceramic-tiling` | `cf610bf` | Tiling gen 1 (estimativa por área) + gen 2 (layout geométrico) | não cablado |
| 3 | `claude/omega-registries` | tiling + merge de 1 | catálogo de capacidades, registry de modelos, mapa de competências | não cablado; `/v1/capabilities` inalterado |
| 4 | `claude/zealous-hawking-hiq6uw` (este) | `main` | documentação Omega, catálogo, gate de licenças, CI, divisão de requisitos, ferramenta de inventário do Acer | — |

**Dependências.**

- 2 e 3 precisam do Core/Unified da fase 2, ou seja, de 1.
- O registry de modelos lê o catálogo de 4 (`docs/aurora-omega/catalog/technologies.json`). Sem ele, falha fechado: nenhum modelo é elegível.
- 4 altera `requirements*.txt` e documentação partilhada com 1. Esperam-se conflitos de texto em README/INSTALLATION ao integrar.

**Ordem proposta:** 1 → 2 → 3 → 4. Cada passo exige uma decisão do proprietário.
