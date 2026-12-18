# Aurora Control Center — supervisor permanente, dashboard única, acesso externo (Fase 2)

Estado: **consolidado, testado em Linux, ainda NÃO ativado no Windows.** Nada do que está em execução (core, gateway, worker, Ollama, Cloudflare Tunnel) foi reiniciado ou alterado durante o desenvolvimento.

## 1. O que é

| Peça | Onde | Função |
|---|---|---|
| Supervisor | `supervisor/service.py` (`pythonw -m supervisor.service`) | processo permanente, só `127.0.0.1:8090`; serve a dashboard original + API de controlo; **funciona com todos os motores desligados** |
| Gestor | `supervisor/manager.py` | arranque/paragem ordenados (Ollama → worker → núcleo → gateway), saúde real, drenagem, watchdog com disjuntor, adoção de processos existentes |
| Túnel | `supervisor/tunnel.py` | liga/desliga/adota o Cloudflare Tunnel; verificações de segurança que **bloqueiam** a exposição |
| Cofre | `supervisor/secrets_store.py` | credenciais internas no **Windows Credential Manager** (nunca ficheiros, nunca variáveis de sessão PowerShell) |
| Bandeja | `supervisor/tray.py` | ícone junto ao relógio e menu |
| Lançador | `supervisor/launcher.py` | alvo do atalho **AURORA** e da tarefa de arranque (idempotente) |
| Backups | `supervisor/backups.py` | backups verificados (sha256), DPAPI no Windows, restauro com confirmação |
| Instalador | `ops/INSTALL_AURORA.ps1` | idempotente e reversível; `-Status`, `-Uninstall`, `-PurgeSecrets` |

Uma só dashboard (a original, com a mesma identidade visual). Vistas novas: Centro de Controlo, Acesso externo, Backups, Logs, Configurações, Clientes, Modelos, Motores. Ordem de navegação: Operação, Centro de Controlo, Chaves API, Clientes, Atividade, Modelos, Motores, Playground, Acesso externo, Infraestrutura, Versões, Backups, Logs, Segurança, Configurações.

## 2. Credenciais (três independentes)
1. Palavra-passe administrativa (hash scrypt em `data/admin_auth.json`) — Fase 1.
2. Internas (`core_key`, `worker_token`, `local_token` da bandeja): geradas aleatoriamente na instalação e guardadas no Credential Manager (`Aurora/…`). O supervisor passa-as aos processos filhos só no ambiente deles. Não são pedidas nem escritas em disco.
3. Chaves de clientes (`chavedatuaaurora_…`, `cpk_…` legadas): **inalteradas**; a da ConstruPilot não é revogada nem rodada.

> A Aurora atualmente em execução usa uma chave do núcleo que não conheço. A credencial interna nova só entra em vigor quando o **supervisor** reiniciar a Aurora pela primeira vez (isso estabelece também o código em disco como o código em execução).

## 3. Modos de arranque (Configurações)
- **MANUAL** – só supervisor + dashboard (+ ícone) arrancam com o início de sessão.
- **AUTOMÁTICO** – Aurora sobe com o supervisor; sem acesso externo.
- **SERVIDOR** – como automático; depois das verificações de segurança ativa o acesso externo e (opcional) impede a suspensão do Windows com `SetThreadExecutionState` (temporário, não altera o plano de energia).

## 4. Segurança
- Só ações de uma lista fixa (`ACTIONS`); nenhum comando vem do browser. Confirmação obrigatória nas destrutivas.
- Endpoints de controlo: loopback + Host + Origin + sem cabeçalhos de proxy/Cloudflare + sessão + CSRF (reutiliza `admin_api.guard`). O gateway/túnel **nunca** os serve.
- Bandeja → supervisor: `X-Aurora-Local` (token do Credential Manager), loopback, sem proxy.
- Exposição só se passarem: gateway com guarda ativa; 401 sem chave e com chave inválida; 9 caminhos administrativos bloqueados; código em disco = em execução; tudo só em localhost; palavra-passe admin definida; modo servidor; cloudflared presente (Named: token no cofre).
- Logs: chaves/tokens ocultados na leitura; prompts e respostas nunca registados.
- Descoberta durante os testes: **todas** as rotas do gateway (incl. `/health`) exigem chave e pedidos com chave inválida alimentam um limitador global (30/min → 429 para todos). Por isso o supervisor **nunca sonda o gateway por HTTP**: usa TCP + heartbeat `DATA/gateway.json`. As verificações de segurança (que usam chaves inválidas de propósito) são feitas só ao ativar/adotar e ficam em cache 60 s na dashboard.

## 5. Paragem controlada
«Desligar Aurora»: bloqueia novos pedidos (ficheiro `DATA/control/maintenance.json` → gateway devolve 503 `maintenance`), espera pedidos/tarefas em curso (até `drain_timeout_s`, por omissão 60 s, regista o que for interrompido), termina gateway → núcleo → worker (filhos primeiro), e só descarrega modelos/termina o Ollama se «Desligar também o Ollama» estiver ligado (o Ollama é partilhado). O túnel **não** é tocado (controlo próprio).

## 6. Procedimento de ativação coordenada (Windows) — proposto
Pré-requisitos já pedidos antes: `ops\INIT_GIT_OFFICIAL.ps1` e `release init` (STABLE/DEV).
1. `ops\INSTALL_AURORA.ps1 -StartSupervisor` — instala tarefa+atalho, cria credenciais internas, arranca **só** supervisor+ícone. Não toca na Aurora nem no túnel atuais.
2. Abrir o atalho AURORA → http://127.0.0.1:8090 → palavra-passe admin (código local, Fase 1).
3. Janela combinada: Centro de Controlo → **Reiniciar Aurora** (passa a ser gerida pelo supervisor; breve interrupção da API com drenagem). Tem de vir **antes** de adotar o túnel: a verificação «código em disco = em execução» bloqueia a adoção enquanto o gateway antigo estiver a correr com ficheiros entretanto atualizados.
4. Acesso externo → **«Adotar túnel já a correr»** (executa as verificações; não reinicia o túnel; o endereço mantém-se).
5. Configurações → modo de arranque pretendido.
6. Validações Windows da secção 8.
**Aviso:** o túnel atual só precisa de reinício se quiseres que o supervisor o crie com `--metrics` (para mostrar/copiar o endereço). Nesse caso, num Quick Tunnel **o endereço `trycloudflare.com` muda** e a ConstruPilot terá de ser atualizada; não o faço sem a tua confirmação.
Reverter: `ops\INSTALL_AURORA.ps1 -Uninstall` (dados, chaves e backups intactos).

## 7. Limites conhecidos
- O supervisor arranca **ao iniciar sessão**, não antes dela (tarefa «At log on» do utilizador, sem administrador). Reinício sem login ⇒ nada arranca até iniciares sessão (com o ecrã bloqueado depois disso, continua). Arranque antes do login exigiria serviço do Windows/credenciais — não incluído.
- Terminar sessão (logoff) termina os processos do utilizador.
- Quick Tunnel: o endereço muda a cada reinício; Named Tunnel exige token Cloudflare (guardável no cofre, ainda sem campo na UI).
- Estado `DEGRADED` do gateway por «núcleo indisponível» não é sondado (evita o limitador); aparece como DEGRADED do próprio núcleo.
- A drenagem com pedidos reais em voo não foi exercitada em Linux (só 0 em voo + bloqueio por manutenção).

## 8. Testes — separação rigorosa
### Aprovados em Linux (processos reais; Ollama e cloudflared **simulados**)
- `tests/supervisor_test.py` — **51/51**: supervisor sem motores; dashboard servida com tudo desligado; sessão/CSRF; lista fixa de ações; arranque ordenado e saúde; credenciais só no cofre (não em dados/logs); sem duplicados; conflito de porta (não toca no intruso); manutenção 503; recuperação de núcleo morto; disjuntor (sem ciclo infinito); matar o supervisor não pára a Aurora e o novo adota os mesmos PIDs; modo servidor + túnel simulado; túnel bloqueado sem gateway; backups, verificação, restauro recusado com Aurora ativa; exportação sem segredos; redação de logs; diagnóstico; paragem total e dashboard viva; modos MANUAL/AUTOMÁTICO; canal local da bandeja (token, proxy).
- `tests/supervisor_ui_test.py` — **14/14** (Chrome): ordem da navegação, identidade preservada, Iniciar/Desligar Aurora com confirmação, Acesso externo, Backups, Logs, Configurações, Clientes, Modelos, Motores, sem erros JS.
- Regressão: `admin_auth_test` 43/43, `admin_keys_test` 94/94, `dashboard_ui_test` 20/20, `admin_persist_test` 10/10, `versions_ui_test` 17/17, `auth_ui_test` 11/11.
- `channels_test`: 38/39 — falha `OUTRO.txt não ficou em STABLE` no repositório temporário `/tmp/live` reutilizado por várias execuções; `channels.py` não foi alterado nesta fase; **não resolvido**, a repetir em repositório limpo.

### NÃO testado — exige validação real no Windows (feito por ti)
Credential Manager (ctypes), DPAPI nos backups, tarefa agendada, atalho/ícone, ícone de bandeja e menu, `pythonw` sem janelas, `SetThreadExecutionState`, criação de processos destacados (flags Win32), operação com browser fechado / ecrã bloqueado / após reinício, libertação real de VRAM, cloudflared real (metrics/URL), Named Tunnel, PowerShell do instalador (sem `pwsh` aqui: **nem sequer foi analisado sintaticamente**), `core_python` = Python312 do sistema.


## Release candidate — instalação, validação, recuperação

**Instalar (um comando):** `powershell -ExecutionPolicy Bypass -File C:\AuroraAPI\ops\INSTALL_AURORA.ps1`
(valida sintaxe dos .ps1, SHA-256 contra `ops\integrity_manifest.sha256`, dependências por componente, portas/processos, backup verificado, tarefa «Aurora Supervisor», atalho AURORA, ícone da bandeja; reverte tudo se falhar; relatório em `reports\install-*.txt`). Desinstalar: `-Uninstall`.

**Validar (um comando):** `C:\AuroraAPI\.venv\Scripts\python.exe -m supervisor.validate` (nada é iniciado). Com `--engines` arranca os motores, usa chaves temporárias (revogadas no fim), desliga e repõe o estado OFF. Nunca cria túnel.

**Limitação:** o supervisor arranca no *início de sessão* do Windows (tarefa agendada AtLogOn); antes do login nada corre. Modo inicial: MANUAL.

**Revogação:** `data\revoked.json` é um registo só de acréscimo; restaurar um `keys.json` antigo ou um backup não reativa chaves revogadas.

**Rollback:** backup pré-fase em `backups\phase3-pre-20261202` (SHA256SUMS.txt) e `backups\install-*`; restauro pela dashboard (Backups) ou `supervisor.cli`.

### Matriz de validação
| Área | Estado |
|---|---|
| Supervisor, UI, auth admin, chaves, revogação, canais STABLE/DEV (Linux) | Aprovado em Linux (51/51, 14/14, 43/43, 94/94, 9/9, 39/39) |
| Ollama, cloudflared | SIMULADOS |
| Credential Manager, DPAPI, tarefa, atalho, bandeja, pythonw, RAM/VRAM, reinício, ecrã bloqueado, suspensão, Cloudflare real, drenagem real, falhas induzidas | PENDENTE no Windows real (`supervisor.validate` cobre os automatizáveis) |

### Atualização sem reinstalar, processos antigos e Git oficial
- `ops\APPLY_UPDATE.ps1` verifica a integridade, reinicia **só** o supervisor e o ícone, e mostra os processos antigos adotáveis. Com `-ShutdownLegacy` desliga de forma controlada core/gateway/worker e o cloudflared que aponta para o gateway da Aurora (o Ollama só com `-IncludeOllama`). Equivalente na dashboard: «Desligar Aurora» e «Desativar acesso externo» (os processos antigos são adotados pelo marcador da linha de comandos). Um gateway antigo (sem o código novo) não publica pedidos em curso, por isso não há drenagem real até ao próximo arranque.
- `ops\FINALIZE_GIT_RELEASE.ps1 [-Execute]` verifica o `.gitignore` das credenciais, exige identidade git, corre `INIT_GIT_OFFICIAL.ps1` e `release init`.
- Testes manuais guiados (`python -m supervisor.manual <teste> pre|post`): `reboot`, `lock`, `sleep` (janela elevada), `cloudflare`, `drain --yes --key-env VAR`, `failures --yes`.

### Saúde dos serviços: processo ≠ porta ≠ servidor HTTP ≠ serviço operacional
O supervisor distingue por componente: sem processo · porta fechada · **porta aberta sem resposta HTTP** · HTTP ativo mas com a API real lenta/em erro · **HTTP ativo com dependência em baixo** (ex.: o Core vivo mas o Ollama não responde: `DEGRADED` com a causa, nunca morto) · operacional. Contratos usados: Ollama `GET /api/tags` (é o que o Core usa), Core `GET /health` (200; 503 = modelo indisponível; espera até 12 s porque o próprio Core espera 5 s pelo Ollama), Worker `GET /health`, Gateway só TCP + sinal de vida (nunca HTTP). Os clientes HTTP ignoram proxies do sistema (`trust_env=False`). Uma sondagem perdida não faz a falha (são precisas 2); um processo jovem está `STARTING`, não falhado.
- Um processo ativo sem HTTP funcional **nunca é duplicado nem terminado** se não foi iniciado pelo supervisor: devolve-se um erro explícito.
- O Ollama passa a parar com a Aurora por defeito (configurável) e, ao parar, fecha primeiro a app da bandeja que o reiniciaria. O arranque automático do Windows do Ollama não é alterado: o diagnóstico mostra-o.
- Se um processo iniciado pelo supervisor morrer, o histórico regista o código de saída.
- Diagnóstico num comando (só leitura, sem credenciais): `C:\AuroraAPI\.venv\Scripts\python.exe -m supervisor.diagnose` → `reports\diagnostic-*.txt`.

## Atualização consolidada — monitorização, acesso externo e Chaves API

**Monitorização (porquê deixou de haver lentidão a bloquear a dashboard).** O supervisor corre monitores independentes em segundo plano (Ollama, Core, Worker, Gateway, túnel, Guardian). O estado servido à dashboard (`/control/status`) vem sempre da última leitura em cache (com `age_s`/`stale`), nunca de uma sondagem em linha. Cada componente tem um único voo (sem sobreposição). Separação: *liveness* (Ollama `/api/version`; Core `/live`, com recurso a `/health`), *readiness/profunda* (Ollama `/api/tags`; Core `/health`), limitada a 12 s quando pronto. O Guardian tem estado próprio (Operacional / Degradado / Indisponível / A iniciar / Estado desconhecido); falha de monitorização não é falha do serviço. Memória = árvore de processos (resolve o «stub» de ~4 MiB do venv); VRAM só via `nvidia-smi` (n/d se indisponível). Os timeouts NÃO foram alterados antes de medir: `python -m supervisor.diagnose` mede latência real com/sem proxy do sistema, CPU/RAM e `/live` vs `/health`.

**Acesso externo.** «Ativar acesso externo» é um trabalho por passos (serviços → segurança → arrancar → seguir → endereço → verificar → Base URL) com estado, causa concreta e solução por passo. As verificações de segurança não são relaxadas (admin nunca exposto, fecha o túnel se `/admin`, `/admin/api/*` ou `/v1/guardian/status` forem alcançáveis). cloudflared em falta é reportado pelo passo «start» com os locais procurados. QUIC→HTTP/2 automático após 30 s sem ligação. Base URL termina em `/v1`.

**Chaves API.** Formato `chavedatuaaurora_` + ≥256 bit; chave completa só mostrada na criação; a lista mostra apenas uma pré-visualização mascarada (`hint`). Permissões: «Todas as capacidades disponíveis» (nunca administração) ou «Acesso restrito». Ações: editar nome, permissões, utilização, suspender, reativar, rodar, revogar (confirmação só na revogação; efeito imediato).

**Correção de defeito real.** Parar e arrancar só o Gateway deixava `maintenance.json` ativo (clientes com 503). `stop()` limpa a marca de drenagem e `start()` remove restos anteriores. Coberto por `control_center_test`.

**Navegação.** A página mostra-se de imediato (esqueleto por CSS `:empty`, sem elementos filhos), dados em segundo plano, pedidos anteriores cancelados, cache curta de GET, indicador «atualizado há X s / dados desatualizados».

**Medições (Linux, Chrome headless, Ollama SIMULADO — NÃO são medições Windows):** troca de página mediana ~0 ms (máx 2 ms); primeiro conteúdo real a frio mediana 11 ms, máx 336 ms; `/control/status` em cache mediana ~1 ms. Nenhum objetivo de desempenho é dado como cumprido no Windows até haver medições reais (`nav_perf_test.py` e o diagnóstico fornecem o método).
