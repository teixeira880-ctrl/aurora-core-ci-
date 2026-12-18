# Correções transferidas do PR #2 (2026-12-04), autorizadas pelo proprietário

**Âmbito:** 3 correções (secções 1 a 3) e, com autorização separada, a correção da corrida em `app.py` (secção 4). **Nenhuma funcionalidade do Construction 360° foi incluída.**

| Origem (PR #2) | Ficheiro neste PR | Alteração |
|---|---|---|
| `ae3739a` | `requirements.txt` | `opentelemetry-api<1.46`. Só esta linha e o comentário: o lock e os avisos de licença do PR #2 **não** foram transferidos |
| `c6ac71f` | `aurora_unified/authlimit.py`, `aurora_unified/tests/test_p2_f01_auth.py` | Limitador de falhas de autenticação: count-min de profundidade 2 |
| `ecf3a6e` | `aurora_unified/tests/test_p2_f01_auth.py`, docstring de `authlimit.py` | Teste de colisão determinístico (slots fixados, sem depender do salt aleatório) |
| novo | `docs/engineering/phase2/tools/limiter_collision_check.py` | Verificação estatística do limitador (versão atual ou anterior) |

## 1. `opentelemetry-api` 1.46.0
- **Causa:** o `opentelemetry-api` 1.46.0, uma dependência transitiva do FastAPI sem versão fixada, tornou keyword-only os argumentos de `get_logger()`. O FastAPI 0.165.0 passa-os por posição, o que dá `TypeError` em todos os pedidos.
- **Reprodução neste ramo, antes da correção** (ambiente limpo, `requirements.txt` do head `1983e48` e `pypdfium2==5.15.2`): resolveu para o 1.46.0 e o `test_p2_*` deu `FAILED (errors=62)` em **3.13 e 3.12**.
- **Depois da correção:** com o 1.45.3, `test_p2_*` dá 118 OK e o conjunto completo (`test_*.py`) dá 130 OK, em 3.13 e 3.12. `ops/smoke_clone.py` dá rc 0 nos dois.
- **Compatibilidade:** o 1.45.3 exige Python 3.10 ou superior.
- **Vulnerabilidades:** os 23 pacotes instalados (`pip_freeze_clean_install.txt`) foram consultados no PyPI JSON e **nenhum tem vulnerabilidades reportadas** (`pypi_vulnerabilities.json`). Isto não cobre as bibliotecas nativas incluídas nas wheels; o api.osv.dev está bloqueado no laboratório.

## 2. Limitador de falhas de autenticação
- **Causa da falha do CI no PR #2** (run 47397867400, `unit (3.12)`):
  - havia uma única tabela de 4096 slots, com salt aleatório por processo;
  - dois clientes distintos partilham um contador com probabilidade de cerca de 1/4096;
  - por isso, um **cliente inocente podia ser bloqueado** pelas falhas de outro.
- **Medição com `tools/limiter_collision_check.py`:**

| Versão | Bloqueios falsos do cliente inocente | Atacante não bloqueado ao atingir o limite (por cliente) | Chave revogada em 200 IPs não bloqueada ao atingir o limite | Falhas até ao bloqueio (mín. / média), com 4000 clientes a encher as tabelas |
|---|---|---|---|---|
| Anterior (1 tabela) | **54 / 200 000** | 0 / 2000 | 0 / 2000 | 24 / 29,04 |
| Nova (2 tabelas) | **0 / 200 000** | **0 / 2000** | **0 / 2000** | 26 / 29,53 |

- **A segurança não diminui:**
  - um sketch count-min **nunca subconta**, por isso um atacante é sempre bloqueado ao fim de no máximo `per_client` falhas, e uma chave revogada ao fim de no máximo `per_key`. Verificado: 0 casos em contrário nas duas versões;
  - as colisões só podem antecipar o bloqueio, e com 2 tabelas antecipam menos;
  - o tráfego autenticado não passa pelo limitador;
  - a memória é o dobro (2 × 4096 inteiros) e continua limitada.
- **Probabilidade residual de bloqueio falso:** cerca de 1/4096² por par de clientes. **Não é zero.**

## 3. Regressão integral (ambientes limpos, versões instaladas a partir do `requirements.txt` corrigido)
- `REGRESSION_py313.txt` e `REGRESSION_py312.txt`: todos os componentes rc=0 nas duas versões:
  - test_p2 118;
  - parity 31/31;
  - phase2 49/49;
  - worker 15/15;
  - worker_cancel 5/5;
  - admin_keys 94/94;
  - admin_persist 10/10;
  - guardian 14/14;
  - channels.
- A primeira linha indica `dirty_tracked_files=3`, porque a regressão correu antes do commit sobre exatamente estes 3 ficheiros.

## 4. Corrida no limite de concorrência por chave (`aurora_unified/app.py`), transferida com autorização própria do proprietário
- **Origem:** `b352cf5` no PR #2. A falha apareceu no CI do PR #2 (run 47373642687, head `d26e770`, nas duas tentativas): `per-key concurrency cap (max_conc=1) -> one 429` recebeu `{0: 200, 1: 200}`.
- **Causa (time-of-check/time-of-use):** no middleware `Guard`, o limite `max_conc` era verificado **antes** do `await` da leitura do corpo, e `_inflight[kid]` só era incrementado **depois** desse `await`. Vários pedidos com corpo lento passavam todos a verificação antes de algum incrementar o contador.
- **Correção (só `app.py`):** a verificação **autoritativa** e a reserva ficam adjacentes, **sem `await` entre elas** (um só ciclo de eventos), depois da leitura do corpo. A verificação antecipada mantém-se como filtro barato, para rejeitar cedo sem receber o corpo.
  - **Diferença intencional em relação ao `b352cf5`**, que removeu a verificação antecipada.
  - A decrementação continua no `finally`. Não há locks novos.
- **Testes:**
  - novo `tests/test_p2_conc_cap.py`, determinístico (a aplicação interna fica retida até ser libertada);
  - `tests/phase2_test.py`, "CHANGED CHECK (2026-12-04)": um pedido SLOWFOREVER retido e um segundo pedido, que tem de dar 429. **O critério não muda.**
- **Reprodução:**

| Árvore | `test_p2_conc_cap` (10 execuções, 3.13) | Execuções anteriores (sessão anterior) |
|---|---|---|
| Antes (`eb37cd3`) | **10/10 falham**: `2 != 1 : max_conc=1 but 2 requests reached the app concurrently` | 10/10 falham (3.13) |
| Depois | **10/10 OK** | 0 falhas em 30 (3.13) e 0 em 30 (3.12) |

- **Stress, isolamento, autenticação e desempenho** (`docs/engineering/phase2/tools/conc_cap_stress.py`, em processo via ASGI, sem modelo). Resultados brutos em `conc_cap_stress/*.json`.
  - Cada ronda:
    - 200 POST simultâneos com corpo lento para a chave A (`max_conc=3`);
    - 2 para a chave B (`max_conc=2`);
    - 50 com chave inválida;
    - 5 GET;
    - para a chave C (`max_conc=1`): um corpo que nunca termina e um corpo acima do limite.
  - Depois, libertação e verificação de fugas e de reutilização.

| Árvore | Python | Execuções × rondas | Falhas de invariantes | Tempo máximo da libertação até todas as respostas | Latência sequencial mediana / p95 | Débito concorrente |
|---|---|---|---|---|---|---|
| Antes | 3.13 | 3×10 | **40 por execução**: entram 200 de 200 pedidos da chave A com o limite 3 | 0,048–0,072 s | 1,00–1,06 / 1,30–1,47 ms | 761–818 pedidos/s |
| Depois | 3.13 | 3×10 | **0** | 0,011–0,012 s | 1,03–1,07 / 1,35–1,41 ms | 744–880 pedidos/s |
| Antes | 3.12 | 1×10 | **40** (`inflight A = 200`, 200×200 e 0×429) | 0,075 s | 0,96 / 1,32 ms | 833 pedidos/s |
| Depois | 3.12 | 2×10 | **0** | 0,011–0,012 s | 0,91–0,99 / 1,32–1,37 ms | 792–841 pedidos/s |

  - Valores lidos dos JSON em `conc_cap_stress/`.
  - Uma execução adicional de 20 rondas da versão nova em 3.13 deu também 0 falhas, mas **não foi guardada**. Por isso não entra na tabela. A sua latência (1,43 / 1,63 ms, 697 pedidos/s) mostra a variação entre execuções no mesmo contentor.
  - **Alteração do instrumento depois de um resultado:** a primeira execução (3 rondas, versão nova) indicou "8 requests of key A entered". A causa estava no script: a aplicação interna contava também os 5 GET da mesma chave (3 + 5 = 8). O script passou a contar só os POST, e todas as execuções desta tabela foram feitas depois dessa correção, nas duas árvores.
  - **Verificado em todas as rondas da versão nova:**
    - exatamente 3 pedidos de A entram e 197 recebem 429;
    - B não é afetado pela saturação de A (2/2 entram, 200);
    - as chaves inválidas nunca chegam à aplicação e não ocupam lugar. Recebem 401 ou 429: o limitador de falhas de autenticação (secção 2) bloqueia o mesmo cliente depois de várias falhas, e isso é o comportamento pretendido;
    - os GET não contam para o limite;
    - um pedido ainda a enviar o corpo não ocupa lugar;
    - um corpo acima do limite dá 413 sem ocupar lugar;
    - `_inflight` volta a 0 em todas as chaves (sem fugas);
    - sem deadlock (todas as respostas até 0,012 s após a libertação; o limite do teste é 10 s);
    - depois da rajada, a chave volta a aceitar pedidos.
  - **Desempenho:** sem diferença mensurável; a variação entre execuções da mesma árvore é maior do que a diferença entre árvores.
  - **Limite desta medição:** é feita em processo, sem rede nem uvicorn. A regressão abaixo cobre o caminho real.
- **Regressão integral** (`REGRESSION_race_py313.txt` e `REGRESSION_race_py312.txt`): todos os componentes rc=0 nas duas versões.
  - A primeira linha indica `commit eb37cd3 dirty_tracked_files=2`: a regressão correu **antes do commit**, com `app.py` e `phase2_test.py` já alterados.
  - Depois disso, só mudaram comentários (referência ao ramo do PR #2) e documentação. O CI repete-a no head final.
  - Resultados por componente:
  - test_p2 119;
  - parity 31/31;
  - phase2 49/49;
  - worker 15/15;
  - worker_cancel 5/5;
  - admin_keys 94/94;
  - admin_persist 10/10;
  - guardian 14/14;
  - channels.
- **Restantes testes:** o conjunto `test_*.py` dá 131 OK em 3.13 e 3.12, e `ops/smoke_clone.py` dá rc 0 nos dois.
  - A primeira tentativa da regressão em 3.12 foi **recusada pelo próprio script** ("loopback ports already in use: 8100 8101"), porque foi lançada logo a seguir à de 3.13, enquanto essa pilha ainda terminava. Repetida segundos depois, passou. Não é uma falha da aplicação.
- **Estado alterado antes de um 429 tardio:** verificado por leitura de `app.py`.
  - Antes da verificação antecipada já se tinha registado o pedido no limitador de taxa (`_limited` acrescenta o instante) e, se for um turno novo, criado a entrada em `_turns`.
  - Um 429 tardio (depois da leitura do corpo) **não reserva nem cobra nada além disso**. É exatamente o mesmo estado que um 429 antecipado deixa, e o mesmo que já deixavam um 408 ou um 413.
  - **Não há reserva em `_inflight` sem a libertação correspondente:** o incremento é a última instrução antes do `try/finally`.
- **Corrida residual, não corrigida:** o limite `daily_requests` tem a mesma forma de TOCTOU suave (verificação antes do `await` do corpo e contabilização depois). O efeito máximo é exceder a quota diária em alguns pedidos simultâneos. Fica reportado; mexe na contabilidade de quotas e **não foi alterado**.

## Não transferido
Nada do Construction 360° (motores, contratos, benchmark, avaliação de modelos, lock e avisos de licença do PR #2).
