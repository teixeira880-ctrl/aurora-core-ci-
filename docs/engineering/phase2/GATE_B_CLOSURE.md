# Gate B — fecho condicionado

Data: 2026-12-04. Ramo `claude/gate-b-closure` = `engineering/project-absolute-phase2` em `cf610bf` + commits de fecho. O ramo original não foi alterado.
Executor: o mesmo que produziu o Gate B. Esta é uma **reprodução e correção pelo mesmo executor**, não uma verificação independente. As revisões do Advisor foram feitas na mesma sessão, por isso também não são independentes.
Ambiente: contentor Linux, 4 CPU, 16 GB, **sem GPU**. Ollama **SIMULADO** (stubs): nenhum valor desta página é inferência real.

## 1. Pedidos do proprietário e resultado

| Pedido | Resultado | Evidência |
|---|---|---|
| Reexecutar o p95 administrativo sob saturação | **17,6 ms** (48/48 OK) com o cálculo saturado (90,4 % 503 `gateway-lane:calc`). Numa execução anterior, em `0906f51`, deu 18,6 ms. O valor guardado em T6 era 8,7 ms. Condições diferentes: stub v2, `STUB_DELAY=2`, 30 chaves. Continua abaixo dos 100 ms usados em T2 | `evidence/gate_b_closure/bench_closure.json` (`commit 53790fa`, `tree_dirty false`, clone novo) |
| Falha de citação em `pdf.search` | **Corrigida.** Causa: o fixture `native.pdf` tinha 1 página e o teste esperava a citação na página 2. O motor estava correto. Agora o worker passa 15/15 | `b650221`; `regression/worker.log` |
| Classificação `unverified` do motor science | **Corrigida na origem.** `science_inputs.py` liga nós, valores, ponto, limites e ordem a palavras do texto. O LLM só confirma: se discordar, há abstenção (`llm_disagreement`). Quando o texto nomeia os papéis mas estes não são utilizáveis, o orquestrador abstém-se sem calcular (`science_inputs.ABSTAIN_REASONS`): listas com vírgula ambíguas, listas repetidas, listas de comprimento diferente, nós duplicados ou uma ordem não lida. Uma ordem não numérica do LLM conta como discordância. Sem palavras-chave de papel, mantém-se o caminho antigo, só de presença, com estado `unverified` | `69d8d2f`, `53790fa`; `test_p2_gate_b_closure.py` (11 testes) e 5 em `test_p2_f02_units.py` |
| Inconsistências de configuração dos testes | Caminhos `/home/claude/...` substituídos por caminhos relativos ao ficheiro em 11 testes. `phase2_test` configurável por ambiente, com entrada antiga corrigida (F02). Um único comando: `tools/run_gate_b_regression.sh`. O `run_baseline.sh` já não salta o `admin_auth`. Corrigido um teste intermitente (§3) | `8ba5cf1`, `0906f51`, `4cfa728` |
| Ausência de regressões | Ver §2. Tudo foi corrido a partir de um **clone novo**, com os symlinks `/home/claude/{aua,core,p2}` da sessão afastados | `PROVENANCE.txt`, `regression/`, `baseline/` |

**Alteração a uma decisão do Gate A.** O teste `test_science_not_labelled_deterministic` foi substituído. Os casos com papéis explícitos passam a `deterministic=True` e `completed`. O caminho só de presença continua a existir e continua `unverified`. Isto precisa de conhecimento do proprietário.

## 2. Regressão (clone novo em `53790fa`, árvore limpa, Python 3.13)

| Suite | Resultado | Antes do fecho |
|---|---|---|
| `test_p2_*` | 111/111 (também 111/111 em Python 3.12.3) | 96 (1 deles substituído por 5; +11 novos) |
| `parity_test` | 31/31 | 31/31 |
| `phase2_test` (stub v2) | **49/49** | 31 PASS + 1 FAIL (`science`), terminava com erro antes do fim; não corria completo desde o Gate A |
| `worker_test_container` | **15/15** | 14 + 1 falha (`pdf.search`) |
| `worker_cancel_test_container` | 5/5 | 5/5 |
| `admin_keys_test` / `admin_persist_test` | 94/94, 10/10 | iguais |
| `guardian_test_container` | 14/14 | 14/14 |
| `channels_test` | 39/39 | 39/39 |
| `run_baseline.sh` | smoke_clone, buffered_sse, revocation, admin_auth, phase2_units, build_ifc e build_dwg com rc=0. Lab: 101 testes com 1 erro (`SystemRoot`, só Windows), depois de colocar o `python.wasm` ignorado pelo git (ver `PROVENANCE.txt`). Supervisor com rc=1 (túnel simulado) | Iguais a `regression_slice1` (em `0906f51`, as linhas FAIL diferiam só em `uptime_s`) |

Fugas de âmbito: 150 pedidos sem o scope necessário, todos 403; `leaks_200 = 0`.

**Caminhos ainda fixos fora deste conjunto.** `supervisor_test`, `supervisor_health_test`, `supervisor_ui_test` e `control_center_test` usam helpers em `/home/claude/svtest` e `/home/claude/gwtest` que não estão no repositório. Essas suites não fazem parte da regressão do Gate B. O valor por omissão `AUA_P2_FX` do `phase2_test` é sobreposto pelo runner.

## 3. Riscos residuais

- **Colisões no `FailureLimiter`.** O limitador agrupa as identidades em 4096 posições com sal aleatório. Numa simulação com 20 000 sais, a chave revogada colidiu com uma das 31 identidades de cliente em 0,67 % dos casos e foi contada a dobrar. Isso tornava o teste intermitente; o teste passou a ser determinista. Em produção, uma colisão pode bloquear uma identidade um pouco antes do limite, o que é seguro mas impreciso. O limitador não foi alterado.
- **Cobertura do `science_inputs`.** A gramática cobre PT e EN com palavras-chave explícitas. Textos fora dela caem no caminho só de presença, que continua `unverified`. A ordem máxima é 3.
- **Ambiente.** Nada foi medido no Acer nem com modelo real. Os números de desempenho valem para este contentor com stubs.

## 4. Fora do âmbito deste fecho

Aprovação de produção e alterações ao Acer. O proprietário aprovou tecnicamente o Gate B (Fase IV) e autorizou o merge sujeito às verificações desta nota; `main` exige uma aprovação de revisão no GitHub, que só o proprietário pode dar. O merge é feito como merge commit (não squash), para que `git revert -m 1` funcione.

## 4a. Revisão independente do código de produto (Fase IV)

Um agente separado reviu o diff de produto de `main...claude/gate-b-closure`, sem ver as conclusões do executor. Não encontrou bloqueadores. Correções aplicadas:

| Constatação | Correção | Teste |
|---|---|---|
| Dois pontos, dois pares de limites ou «derivada» e «integral» no mesmo texto caíam no caminho só de presença e o valor escolhido pelo LLM era calculado (`unverified`) | Novas razões `ambiguous_point`, `ambiguous_bounds`, `ambiguous_operation` em `ABSTAIN_REASONS`: abstenção sem cálculo. Papel ausente continua no caminho só de presença | `test_more_than_one_point_bounds_or_operation_abstains`, `test_science_two_points_never_reach_the_engine` |
| `context.element` não textual (`["slab"]`) dava 500 em `/v1/calculations` | Só aceita texto; o resto gera o aviso `unknown_context_element` | `test_non_string_context_element_is_a_warning_not_a_500` |
| Ordem não numérica do LLM no caminho só de presença dava 500; cadeia com `extract` sem `options.extract` dava 500 | Abstenção; 400 | `test_science_presence_path_non_numeric_order_abstains_not_500`, `test_extract_without_options_extract_is_400` |
| `AUA_FAIL_*` mal formado ou não positivo impedia o arranque | Valor por omissão | `test_malformed_fail_limits_fall_back_to_defaults` |

Os dois testes de robustez foram confirmados por mutação: sem a correção, `test_extract_without_options_extract_is_400` falha com `KeyError`.

**Integridade dos testes.** Uma asserção existente mudou: em `test_abstentions`, «derivada e integral» passa de `operation` para `ambiguous_operation` (o caso passou a abster-se, em vez de seguir o caminho só de presença). Nenhum teste foi removido, saltado ou enfraquecido. `test_p2_*`: **117/117** em Python 3.13 e 3.12.3.

Não corrigido, registado: a rota PDF → betão abstém-se quase sempre em documentos reais, porque o texto inteiro vai para o leitor estrito (datas e números de página geram `range_value`/`unexplained_quantity`). É seguro (nenhum número errado) mas pouco útil; fica para a fase de integração. Sem cabeçalho de IP configurado, todos os chamadores locais não autenticados partilham o orçamento `ip:127.0.0.1` (30/min), o que pode afetar sondas `/health`.

## 5. Rollback do merge em `main`

`main` proíbe force-push (ruleset "Protect main"), por isso o rollback é feito com um PR de reversão:

1. `git fetch origin main && git checkout -b revert/gate-b origin/main`
2. `git revert -m 1 <commit de merge do PR #1>` (ou `git revert <commit>` se o merge for squash)
3. Abrir PR de `revert/gate-b` para `main`; precisa de uma aprovação, como qualquer PR.
4. Depois do merge do PR de reversão, reiniciar o gateway com o código de `main`.

**Dados persistidos.** Verificado: o `keystore.py` de `main` carrega e atualiza uma chave cujo `models` já inclui `aurora-vision` (como ficaria depois de um PATCH pós-merge). `main` só recusaria **adicionar** esse alias num novo PATCH. O PR não altera o formato do `keys.json`, dos ficheiros `usage-*.jsonl` nem do armazenamento administrativo (`keystore.py` não está no diff; `key_migration_report.py` só lê). O rollback não exige migração de dados.

**Efeito funcional do rollback.** Volta o comportamento anterior ao Gate A: o scope `orchestrate` volta a conceder implicitamente os scopes dos passos (F03) e a análise de imagem deixa de exigir o alias `aurora-vision`. Isto reabre a constatação F03; por isso o rollback é uma medida de recurso, não um estado alvo.

**Ramos históricos.** `engineering/project-absolute-phase2`, `audit/project-absolute` e `claude/gate-b-closure` mantêm-se depois do merge.
