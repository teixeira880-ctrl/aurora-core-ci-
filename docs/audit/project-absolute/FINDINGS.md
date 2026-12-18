# Registo único de constatações

Ramo `audit/project-absolute`, base `ac6ce63`, ambiente Linux efémero (2026-12-03). Os restantes documentos remetem para estes identificadores.

## Classes de evidência

| Classe | Significado |
|---|---|
| **EXEC** | Executado nesta auditoria. O log ou o JSON está em `evidence/` |
| **SIM** | Executado nesta auditoria com o modelo substituído por um stub. Prova o comportamento do código, não a qualidade de um modelo |
| **COD** | Verificado só pela leitura do código, com a linha citada |
| **AGT** | Recolhido pelo agente de levantamento do laboratório. As citações foram confirmadas por amostragem pelo executor |
| **HIST** | Relatado pelo Codex ou pelos documentos `AURORA_*`. Não foi reproduzido |
| **N/V** | Não verificável neste ambiente |

## Prioridades

| Nível | Critério |
|---|---|
| P0 | Bloqueia a exposição externa ou produz resultados de engenharia errados com aparência de certificados |
| P1 | Bloqueia a produção comercial ou a visão de plataforma |
| P2 | Degrada a fiabilidade, a manutenção ou a portabilidade |
| P3 | Higiene |
| P4 | Evolução futura |

## Constatações

| ID | P | Componente | Constatação | Evidência | Classe |
|---|---|---|---|---|---|
| F01 | P0 | Gateway | O contador de autenticações falhadas é **global** (`aurora_unified/app.py:90-92`, `config.py:42`, `FAIL_LIMIT = 30`). Trinta e um pedidos com chave inválida de um único cliente bloqueiam durante 60 s **todas** as chaves válidas com HTTP 429. Medido em loopback. **Se** o túnel estiver ativo (não verificado aqui, N/V), qualquer pessoa na Internet consegue negar o serviço, porque por trás do cloudflared todos os pedidos chegam de 127.0.0.1. O próprio Supervisor reconhece o efeito e não sonda o Gateway por HTTP (`supervisor/manager.py:208`) | `evidence/audit_probe.json` → `B_global_auth_lockout`: `valid_key_after = 429` | EXEC |
| F02 | P0 | Orquestrador / ConstruPilot | A "ancoragem" de números confirma apenas que o valor aparece no texto (`orchestrator.py:29-32`). Não verifica a unidade nem o papel do valor. Com "espessura 18 mm", um parse para `thickness_cm=18` é aceite. O resultado é **43,2 m³**, com `status: completed` e `deterministic: true`, quando o valor correto é 4,32 m³ (erro ×10). A troca entre área e espessura também passa. Com "0,18 m", `numbers()` devolve {0, 0.18, 18}, pelo que tanto `thickness_cm=18` (correto) como `thickness_cm=0.18` (subestimação ÷100) ancoram. `thickness_cm=0` também ancora, mas o motor rejeita-o (400). Este caso só foi demonstrado ao nível da função, não de ponta a ponta | `evidence/grounding_probe.txt`, `evidence/grounding_018m.txt` (EXEC); `evidence/stub_model_probe.json` → `F_unit_error_end_to_end` (SIM) | EXEC + SIM |
| F03 | P1 | Gateway / autorização | As restrições de modelo e de âmbito são contornadas por `/v1/aurora/run`. Uma chave com `scopes=[orchestrate]` e `models=[aurora-fast]` recebe 403 no chat direto com `aurora-pro`. Pela orquestração chega ao chat livre com o modelo `qwen3:4b-instruct` (aurora-pro). A verificação de modelo só cobre `MODEL_PATHS` (`app.py:161`), e o orquestrador fixa `aurora-pro` (`orchestrator.py:54`, `263-267`) | `evidence/stub_model_probe.json` → `G_scope_model_bypass` | SIM |
| F04 | P1 | Gateway / Core | O cálculo determinístico usa a mesma fila `heavy` que a inferência (`app.py:337`, `lane.py:46`: 2 ativos e 6 em espera, global) e o mesmo slot do Guardian (`v888_guardian.py:10`, `MAX_ACTIVE=1`). Um cálculo de 10 ms passou a demorar **29 s** com dois chats lentos em curso. Com 32 pedidos de cálculo em simultâneo, 19 receberam 503 | `evidence/stub_model_probe.json` → `E_calc_during_slow_chat` (SIM); `evidence/audit_probe.json` → `C_concurrency_no_inference` (EXEC; as linhas `concurrency_1/8/32` correspondem a 4, 32 e 128 pedidos em simultâneo) | EXEC + SIM |
| F05 | P1 | Core | A plataforma inteira processa **uma inferência de cada vez**: `server/main.py:50` define `Semaphore(1)` e o Guardian tem `MAX_ACTIVE=1`. A fila justa por principal está bem desenhada, mas o débito é o de um único pedido | Código; `evidence/routes_core.txt` | COD |
| F06 | P2 | Core | A porta do Ollama está fixa em `server/main.py:43` e `server/lab_v6.py:40`. O Supervisor, por sua vez, permite configurá-la (`manager.py:21`, `admin_api.py:17`). Com Ollama noutra porta, o Core fica DEGRADED: o Supervisor passou de 44/52 para 50/52 quando o stub foi também posto em 11434 | `evidence/unified/supervisor_test_adapted.log`, `sv_o11434.log` | EXEC (simulado) |
| F07 | P1 | Orquestrador | O chat livre devolve números do modelo sem verificação (`orchestrator.py:263-267`), com `status: completed` e apenas uma linha em `limitations`. Uma pergunta como "quanto custam 3 sacos a 5 €" é classificada como `chat`. A visão também devolve leituras numéricas não verificadas: a comparação com o OCR só é registada (`orchestrator.py:239-253`) | `evidence/grounding_probe.txt` (intent), código | EXEC + COD |
| F08 | P2 | Orquestrador | O formato numérico português não é reconhecido. `numbers("área 1.240,5 m2")` devolve {1.240, 2, 5}, e o valor correto 1240,5 é rejeitado, o que provoca uma abstenção indevida. O "2" de "m2" passa a contar como número ancorado | `evidence/grounding_probe.txt` | EXEC |
| F09 | P1 | Motor de cálculo | O cálculo do Core é **uma operação**: `concrete_volume` (`server/compute.py:5-27`). Usa Decimal e está correto (6/6 vetores válidos exatos; 10 entradas inválidas rejeitadas com 400), mas tem lacunas: não há limites de plausibilidade (uma laje de 50 m, `thickness_cm=5000`, é aceite e calculado com exatidão (200, 500 m³), porque `lab_v6.py:12` permite até 100 000 cm); não há política de arredondamento (devolve "330000.00" ou "500"); e não há hash dos dados de entrada, versão do motor nem norma aplicável na resposta | `evidence/audit_probe.json` → `A_calculation_vectors` | EXEC |
| F10 | P2 | Motores IFC/DWG | Os motores fazem **inventário**, não medição. Declaram-no corretamente (`measurement_authorized=false`). Compilam em Linux (.NET 10.0.115, 0 avisos) e correm nas 9 fixtures IFC e num DWG sintético. A normalização de unidades está correta, mas usa `double` (`0.12000000000000001` em km, `engines/ifc/Program.cs:264-310`). As fixtures são sintéticas, com 19 a 32 registos. O DWG foi escrito e lido pela mesma biblioteca, o que prova autoconsistência, não interoperabilidade | `evidence/engines/` | EXEC |
| F11 | P1 | Supervisor | Em Linux não há backend de segredos de produção. `testfile` grava em texto claro, por omissão em `/tmp/aurora_testsecrets`, e só aplica `chmod 600` depois de escrever (`supervisor/secrets_store.py:14-17`, `38-59`). Isto bloqueia o caminho pelo Supervisor em servidores Linux. Core, Gateway e worker recebem os segredos por variáveis de ambiente | Código; bandit B108 | COD |
| F12 | P1 | Plataforma | O estado é de nó único. Chaves em `keys.json` com lock por ficheiro (`keystore.py:75-92`), uso em JSONL, ficheiros em disco, limites de taxa e tarefas em memória (`app.py:26`, `tasks.py`). Dois processos do Gateway não partilham limites nem tarefas | Código | COD |
| F13 | P2 | Testes | 17 dos 22 harnesses de `aurora_unified/tests` e `gateway/real_tests.py` não correm num clone limpo. Têm caminhos fixos (`/home/claude/core`, `/tmp/aua_key`), dependem de ficheiros ausentes (`stub2.py`, `stack.sh`, `fx/`) ou exigem Playwright. Não há runner único, CI nem cobertura medida | `evidence/unified/*.log` | EXEC |
| F14 | P3 | Laboratório | `rc_audio.py:79` e `rc_creative.py:81,90` só funcionam em Windows (`SystemRoot`/PowerShell). O laboratório passou 100/101 em Linux | `evidence/lab_all_wasi_cv.log` | EXEC |
| F15 | P3 | Worker | `op_status` só procura `dwg.exe`/`ifc.exe` (`worker.py:174-175`) e reporta `false` em Linux, embora `plans.inspect` funcione de ponta a ponta | `evidence/plans_probe_linux.json` | EXEC |
| F16 | P2 | Core | O Core monta 13 routers de laboratório (`/v1/v8` … `/v1/v90`; `server/main.py:445-505`), num total de 80 rotas, 31 delas administrativas. Os routers v82–v87 fazem chamadas à Internet (crossref, Europe PMC, Wikipedia, GitHub). Não são expostos pelo Gateway (allowlist em `core_client.py:8-9`), mas estão acessíveis com a chave do Core | `evidence/routes_core.txt`, `routes_unified.txt` | EXEC + COD |
| F17 | P2 | Arquitetura | Há duplicação: três sistemas de memória (`worker.py:117-135`, `server/v88_memory.py`, `rc576_memory`), quatro tokenizadores lexicais, dois gateways (`gateway/` legado e `aurora_unified/`), dois keystores e o `rc_identity`, além de três servidores HTTP de laboratório | Relatório do agente; `gateway/keystore.py` | AGT + COD |
| F18 | P3 | Worker | `frac()` aceita expoentes sem limite (`worker.py:34-37`). O valor `'1e10000000'` demorou 7,35 s. `science.eval` não está em `ISOLATED`, por isso corre sem o timeout do job. Exige o token do worker | Medição do agente | AGT |
| F19 | P3 | Gateway | O nome do ficheiro entra no `Content-Disposition` sem remover aspas nem CR/LF (`files.py:40`, `app.py:417`). O impacto é limitado: no pior caso, um 500 ou um cabeçalho malformado | Código | COD |
| F20 | P2 | Guardian / API | Todas as respostas `/v1` são guardadas inteiras em buffer (`v888_guardian.py:148-188`, até 16 MiB). O SSE do Gateway é "buffered-sse" (`app.py:282-294`), por isso não há streaming real de tokens | Código; 12/12 testes SSE | EXEC + COD |
| F21 | P1 | Plataforma | Não existe modelo multiempresa. A identidade é a chave; não há entidade organização/produto. O `X-Aurora-Tenant` só subdivide uma chave (`app.py:65-69`, `168-172`). As quotas são por chave (dia/mês) e não há quotas por produto. Os contratos da API não estão versionados além de `/v1` | Código | COD |
| F22 | P1 | IA | Os modelos locais são pequenos (2B–8B, Q4; `models/manifest.json`). Nenhuma inferência real foi executada nesta auditoria. Todos os benchmarks de qualidade dos documentos `AURORA_*` são históricos | `models/manifest.json`; relatório do agente | N/V + HIST |
| F23 | P2 | Laboratório | A sandbox WASI corre no processo anfitrião (`rc575_sandbox.py:34-37`). Tem fuel de 1e9 e 64 MiB, mas não tem prazo em tempo real, e a saída é truncada em silêncio. Os 8 testes passaram. Não está no caminho de produção | `evidence/lab_all_wasi_cv.log`; relatório do agente | EXEC + AGT |
| F24 | P3 | Memória/RAG | A pesquisa vetorial do `v88_memory` é cosseno em Python sobre SQLite (força bruta). O caminho exposto aos clientes (`/v1/aurora/memory`) é lexical, com 32 notas por dono | Código | COD |
| F25 | P3 | Licenças | Falta `config/licenses/` para `qwen3-vl:4b`, usado pelo worker de visão. As dependências Python e NuGet são permissivas (MIT/BSD/Apache; MPL-2.0 no `certifi`) | `evidence/python_licenses.md`, `engines/nuget_vulnerable.txt` | EXEC |
| F26 | P2 | Laboratório | Vários documentos `AURORA_*` contradizem-se: a RC5.7.5B aparece "em validação" e "gate passed", e as contagens de suites variam (39 a 82, contra as 101 definições encontradas) | Relatório do agente | AGT |

## Pontos fortes verificados (a preservar)

| ID | Ponto forte | Evidência | Classe |
|---|---|---|---|
| S01 | O ensaio de clone passa em **Linux**: 4 serviços, 401/403 corretos e `46.224` m³ | `evidence/smoke_clone.log` | EXEC |
| S02 | A autenticação administrativa é sólida: setup de uso único, cookie HttpOnly/SameSite, CSRF, Origin/Host, rejeição de cabeçalhos de proxy, 429 após 5 falhas e logs sem segredos | `evidence/unified/admin_auth_test_adapted.log` (43/43) | EXEC |
| S03 | A revogação é irreversível mesmo com restauro de backup (tombstones) | `revocation_test.log` (9/9) | EXEC |
| S04 | Os ficheiros estão isolados entre chaves: a outra chave recebe 404 e os IDs são validados por regex (`files.py:55`) | `audit_probe.json` → D | EXEC |
| S05 | O cálculo usa Decimal, é exato e rejeita NaN, Infinity, valores negativos, zero e booleanos | `audit_probe.json` → A | EXEC |
| S06 | Todos os serviços estão ligados a loopback, e a allowlist Gateway→Core é fixa, com 7 rotas | `core_client.py:8`, `run_gateway.py:4`, `service.py:317` | COD |
| S07 | Os motores declaram os próprios limites e o worker nunca os promove (`worker.py:157`) | `plans_probe_linux.json` | EXEC |
| S08 | O worker isola jobs num processo filho e mata a árvore ao cancelar ou no timeout (`worker.py:211-239`) | Código | COD |
| S09 | O padrão de arquitetura "o LLM interpreta, o motor calcula e há abstenção" está implementado e é a base certa (falha de execução em F02) | `orchestrator.py:1-3` | COD |
| S10 | As dependências estão sem CVE conhecidos, com licenças permissivas, e o manifesto de integridade bate 89/89 | `pip_audit_*.txt`, `nuget_vulnerable.txt` | EXEC |
| S11 | O laboratório passa 100/101 em Linux com o runtime WASI verificado por hash | `lab_all_wasi_cv.log` | EXEC |
| S12 | Há compatibilidade com as APIs OpenAI Chat, Responses e Anthropic Messages, com erros `unsupported` explícitos | `translate.py`; 12/12 SSE | EXEC + COD |
