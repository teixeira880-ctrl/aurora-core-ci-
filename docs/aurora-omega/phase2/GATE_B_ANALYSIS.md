# Reprodução do Gate B (Project Absolute, fase 2) — commit `cf610bf`

Data: 2026-12-04. Executor da Omega fase II, com Advisor.

**Não é uma verificação independente.** Os 41 commits do ramo da fase 2 têm o mesmo `Claude-Session` desta sessão. Esta é uma reprodução pelo mesmo executor, no mesmo tipo de contentor, a partir de uma árvore limpa em `cf610bf`. Uma verificação independente exige outra pessoa ou sessão e, idealmente, o Acer. Ambiente: contentor Linux, 4 CPU, Python 3.13 e 3.12.3. **Nenhum modelo real, nenhuma GPU, nenhum acesso ao Acer.**

**Veredicto:** os resultados declarados em `docs/engineering/phase2/QUALITY_GATE_B.md` foram **reproduzidos** neste ambiente onde foi possível executá-los. Todas as metas T1–T10 foram reproduzidas. Só o admin p95 sob saturação (parte de T6) não foi reexecutado nesta análise. **Atualização (fase III):** foi reexecutado depois e deu 17,6 ms, 48/48, num clone novo em `53790fa` do ramo `claude/gate-b-closure`. Ver `docs/engineering/phase2/GATE_B_CLOSURE.md` nesse ramo (PR #1, rascunho).

Isto **não** é uma aprovação. A aprovação do Gate B é do proprietário. Ficam abertos os riscos do §5 e as falhas preexistentes do §3, que bloqueiam o caminho de construção.

Evidência: `phase2/evidence/gate_b_cf610bf/`, com os registos citados em cada linha.

## 1. Classificação dos resultados

| Classe | O que inclui |
|---|---|
| **Reexecutado aqui** | suites de regressão, benchmark de concorrência (stub), teste isolado de scopes |
| **Evidência armazenada, não reexecutada** | admin p95 sob saturação; prazo de ~95 s com o modelo pendurado (derivado, não medido, segundo o próprio Gate B) |
| **Simulado** | todos os números de latência e concorrência: `stub_ollama_v2_SIMULATED.py` responde após `STUB_DELAY` s; não é um modelo nem uma GPU |
| **Inferência real** | nenhuma. Não há medição de VRAM, de débito de modelo nem do Acer |

## 2. Metas T1–T10

Benchmark reexecutado com `bench_concurrency.py --only f04,calc,mixed,cancel --levels 1,10,50,100` e `STUB_DELAY=15`, 30 chaves, árvore limpa em `cf610bf` (`bench_rerun_cf610bf.json`).

**Condições diferentes da referência.** O `run_bench.sh` do Gate B usa `STUB_DELAY=15` só no f04 e `STUB_DELAY=2` em `calc`, `chat`, `mixed`, `cancel`, `hung` e `down`. Esta corrida usou 15 em todos os seus cenários. Os cenários `chat`, `hung` e `down` foram depois corridos com `STUB_DELAY=2`, como na referência (`bench_rerun2_chat_hung_down.json`). Com chats de 15 s, `mixed` serve menos chats (4 por nível) do que com 2 s. As sondas de cálculo comparam-se com a meta (p95 < 100 ms), não com os números exatos da referência.

| Meta | Declarado no Gate B | Reexecução | Estado |
|---|---|---|---|
| T1 cálculo durante 2 chats de 15 s < 100 ms | gateway 4–7,5 ms; Core 1,8–8,1 ms | gateway 19,6 / 5,4 / 6,0 ms (por ordem; o primeiro foi o mais lento, causa não verificada); Core 2,2 / 2,4 / 12,3 ms (o terceiro foi o mais lento) | **Reproduzido** |
| T2 sondas com 1–100 chats: 0 % erros, p95 < 100 ms | p95 9,2–24,9 ms | `mixed`: 0 % erros nos 4 níveis; p95 10,1 / 11,6 / 13,4 / 25,1 ms; máximo 182,7 ms a 100 | **Reproduzido** (p95). O máximo isolado passa de 100 ms; a meta é sobre o p95 |
| T3 503 só da camada de cálculo acima da capacidade | 0 % erros até 50; a 100, 90 % de 503 `gateway-lane:calc` | 0 % até 50; a 100: 2792/3103 = 90,0 % de 503, todos `gateway-lane:calc`; débito útil 59/s, p95 1,47 s | **Reproduzido**, incluindo a degradação do débito descrita no risco 2 |
| T4 0 resultados cruzados ou errados | 0 | 0 em `calc` e `mixed`, todos os níveis | **Reproduzido** |
| T5 inferência ≤ limite; débito de chats ±10 % | `max_inflight` = 1; 0,5/s | `chat` (STUB_DELAY=2): `max_inflight` = 1 em todos os níveis; débito 0,49 / 0,50 / 0,50 / 0,50 por s em 1/10/50/100 clientes | **Reproduzido** |
| T6 saturação sem falha global | `chat[100]` 99,5 % 503 `lane.heavy`; admin p95 8,7 ms | `chat[100]`: 3680/3697 = 99,5 % de 503 `gateway-lane:heavy`, 17 servidos, nenhum erro de outro tipo; `mixed[100]`: sondas de cálculo 595/595 OK. O admin p95 sob saturação **não foi reexecutado** | **Reproduzido**, exceto o admin p95 |
| T7 cancelamento | `cancelled` +1, `active` 0 | `core_cancelled_delta` 1, `core_active_after` 0, cálculo seguinte 200 em 8,6 ms, chat seguinte 200 | **Reproduzido** (também `worker_cancel_test` 5/5) |
| T8 modelo pendurado | p95 11,6 ms | sondas de cálculo 35/35, p95 8,9 ms; chats pendurados: 503 aos 30,0 s e 200 aos 41,0 s; recuperação: chat 200 em 2,0 s, 0 ativos | **Reproduzido** |
| T9 modelo em baixo | chat 502 em 18 ms | chat 502 `bad_gateway` em 14 ms; 30/30 cálculos, p95 6,7 ms; `/ready` 503 com `calculations: true` | **Reproduzido** |
| T10 regressão | §3 | §3 | **Reproduzido** |

Memória RSS máxima observada: 187,9–202,8 MB, ainda com stub. Não é uma medição de produção.

## 3. Regressão (reexecutada)

| Suite | Resultado aqui | Gate B declara | Registo |
|---|---|---|---|
| `test_p2_*` Python 3.13 | 96/96 | 96/96 | `test_p2_all.log` |
| `test_p2_*` Python 3.12.3 | 96/96 | — | `test_p2_all_py312.log` |
| baseline (`run_baseline.sh`) | igual: lab 101 testes / 1 erro `SystemRoot`; supervisor 50/52 (DNS do túnel) | igual | `baseline_summary.txt`, `lab_*.log`, `supervisor.log` |
| guardian | 14/14 | 14/14 | `guardian_test.log` |
| admin_keys / admin_persist / parity / channels | 94/94, 10/10, 31/31, 39/39 | iguais | `*_test.log` |
| worker_cancel | 5/5 | 5/5 | `worker_cancel_test.log` |
| worker | 14 PASS / 1 FAIL `pdf.search` | igual | `worker_test_container.log` |
| phase2_test (stub v2) | 31 PASS / 1 FAIL `science` (`unverified`) | igual | `phase2_test_stub_v2.log` |

**Falhas iguais à referência, mas abertas no caminho de construção:**
- `pdf.search`: falha de citação. Pesquisa em PDFs é necessária para plantas e cadernos de encargos.
- `science` responde «2» correto, mas com estado `unverified`. É intencional no Gate A, porém continua sem verificação.

### Primeiras execuções que não coincidiram e configuração não documentada

As 7 suites abaixo não passaram à primeira só com o README. `test_p2_*`, `admin_keys` e `admin_persist` passaram. Cada divergência teve uma causa de ambiente, entretanto corrigida:

| Suite | 1.ª execução | Causa | Necessário |
|---|---|---|---|
| lab | 32 erros | sem `requirements-lab.txt` e sem `python.wasm` | instalar o lab; obter `python.wasm` 3.12.0 e verificar o sha256 contra `models/manifest.json` |
| guardian | `ConnectError`, depois 13/14 | precisa da stack ativa | stack com stub v1 e `STUB_DELAY=2` |
| worker_cancel | 3/5 | `AUA_RC_DIR` aponta por omissão para `/mnt/...` | `AUA_RC_DIR=<árvore>/experimental/rc575` |
| worker | — | fixtures em `fx/` e worker em 8002 com token `wtok` | `make_fixtures.py` |
| parity | `KeyError 'result'` | `/tmp/aua_key` com scopes | criar a chave |
| phase2_test | 28/4, com 3 falhas «sem scope → 403» a mais | ver abaixo | links `/home/claude/aua`, `/home/claude/core`, `/home/claude/p2/fx`; duas chaves com scopes explícitos; `AUA_DATA`/`AUA_LOGS` iguais aos da stack (o teste importa `keystore` no próprio processo) |
| channels | — | repositório «live» novo | `make_live_repo.sh` |

**Causa das 3 falhas de scope, isolada** (`scope_isolation.log`). O `integration_stack.py key` com `--scopes` vazio atribui **todos** os scopes (`aua_defs.SCOPES`). Teste com `GET /v1/files`, scope `files`:

| Chave | Resultado |
|---|---|
| completa, rótulo `integration` | 200 |
| básica explícita, **mesmo** rótulo `integration` | **403** |
| rótulo distinto, `--scopes` vazio | 200 |

Conclusão: não há fuga de permissões por rótulo, porque a chave é procurada por hash (`aurora_unified/keystore.py`). As falhas eram um artefacto da ferramenta de teste.

Risco de ferramenta: uma chave criada com o valor por omissão recebe todos os scopes. Recomenda-se que `integration_stack.py key` exija `--scopes` explícito. Esta alteração não foi feita, porque pertence ao ramo do Project Absolute.

## 4. Critérios de aceitação

| Critério (QUALITY_GATE_B §4) | Situação após reprodução |
|---|---|
| Cálculos não bloqueados por inferência | reproduzido (T1, T2, T8, T9) |
| Filas com limites explícitos | não reexaminado no código nesta análise |
| Saturação sem falha global | reproduzido (`chat[100]`, `mixed[100]`); admin p95 não reexecutado |
| Cancelamento | reproduzido |
| Sem fugas de permissões nem resultados cruzados | reproduzido (T4; teste isolado de scopes) |
| Nada pendente indefinidamente | não reexecutado (prazo de ~95 s **derivado**, não medido, segundo o próprio Gate B) |
| Testes anteriores passam | reproduzido (§3), com 2 falhas preexistentes |
| Metas fixadas antes das alterações | verificável em `7c3a22d`; não reexaminado |

**Critérios propostos para aceitar o Gate B** (decisão do proprietário):
1. Reexecutar o admin p95 sob saturação, ou aceitá-lo explicitamente como evidência armazenada.
2. Plano datado para `pdf.search` e `science unverified` antes da Etapa F.
3. Documentar a configuração dos testes (tabela do §3) no README da fase 2, para que um clone limpo os reproduza.
4. Aceitar formalmente os riscos 3 e 6 abaixo: nada foi medido com inferência real nem no Acer.

## 5. Riscos residuais

Mantêm-se os 9 riscos do QUALITY_GATE_B §6. Os que mais pesam para a especialização em construção:
- **2:** teto de cálculo de ~350–440/s; o débito útil degrada a 100 clientes sem pausa. Foi reproduzido: 59/s.
- **3 e 6:** inferência a 1 por desenho; nada medido com modelo real ou no Acer.
- **4:** worker CPU a 1. Um PDF longo atrasa outro PDF, o que é relevante para plantas.
- **8:** «Project Mastery» não foi encontrado. Também não foi encontrado nesta sessão em nenhum dos repositórios acessíveis (ver `COORDINATION.md`).

## 6. Dependências que bloqueiam a especialização em construção

| Bloqueio | Onde | Efeito |
|---|---|---|
| Gate B por aprovar | proprietário | a Etapa C não começa; os motores ConstruPilot são da Etapa F |
| `pdf.search` falha | worker | leitura de cadernos e plantas em PDF sem citação fiável |
| `science` `unverified` | worker | cálculo simbólico sem verificação independente |
| motores DWG/IFC `UNAVAILABLE` | `engines/` | os binários do Acer não estão inventariados |
| OpenCV `LEGAL_REVIEW_REQUIRED` | lab | visão por OpenCV fora do caminho comercial (`DEPENDENCIES.md`) |

O primeiro incremento da Omega (motor de revestimentos cerâmicos) foi escolhido de forma a **não** depender de nenhum destes bloqueios. Mesmo assim, assenta em código do Gate B que ainda não foi aprovado (`units.py`), ver `FIRST_INCREMENT.md`.
