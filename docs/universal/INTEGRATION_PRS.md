# Integração dos pull requests abertos (2026-12-09)

Ramo: `claude/integration-prs`, criado a partir de `main` (ac6ce63). **Não houve merge em `main`.** Os ramos dos PRs não foram alterados, e o do colaborador também não. Cada PR entrou com `merge --no-ff`, por isso os commits e a autoria originais ficam intactos.

| Ordem | Origem | Autor | Resultado |
|---|---|---|---|
| 1 | PR #3 `review/auditoria-construction-2026-12-04` | teixeira880-ctrl | sem conflitos |
| 2 | PR #4 `docs/collaborator-onboarding-2026-12-08` | proprietário | sem conflitos |
| 3 | PR #1 `claude/gate-b-closure` | sessão Claude | conflitos em `orchestrator.py` e `worker.py`, resolvidos mantendo os dois lados |
| 4 | `claude/aurora-universal` (conversas, streaming, Design System) | sessão Claude | conflitos em `app.py`, `core_client.py` e `v888_guardian.py`, resolvidos mantendo os dois lados |

O PR #2 aponta para `specialization/construction-lab` e assenta no PR #1. Não entra aqui: deve ser reapontado depois de o PR #1 ser aceite.

## Decisões de resolução

Nenhuma funcionalidade de um PR foi retirada para dar lugar a outro.

- **Volume de betão:**
  - primeiro corre o leitor determinístico de dimensões do PR #3 (a × b × c, número de elementos, desperdício, resposta na língua do pedido);
  - esse leitor passa a respeitar as faixas de plausibilidade do PR #1;
  - as quantidades nomeadas ("área 240 m²", "espessura 18 cm") usam o resolvedor do PR #1, com a verificação de concordância com o modelo.
  - **Única remoção:** o caminho "só o modelo lê os números", que já existia antes dos dois PRs. O achado F02 do PR #1 proíbe-o.
- **Imagem:** a autorização do modelo de visão (PR #1, F03) junta-se à alternativa por OCR (PR #3).
- **Autorização:**
  - os passos novos do PR #3 (`calc`, `btp`, `readfile`) recebem regras explícitas;
  - o id do motor é o nome do passo, que é como o PR #3 já os verificava;
  - os tipos de ficheiro continuam protegidos pelos scopes existentes.
- **Respostas compostas:** um passo de chat logo a seguir a um passo determinístico concluído recebe o resultado como facto (PR #3). A resposta final fica com `deterministic=false` e `deterministic_parts`. Em todos os outros casos, os resultados anteriores continuam a ser limpos (PR #1, F02).
- **Conversas e streaming:** passam pela política de modelos do PR #1. O Guardian mantém os escalonadores por classe do PR #1 e ganha a faixa de streaming.
- **Testes ajustados** (nenhuma asserção enfraquecida):
  - o falso `run` de `test_image_fallback` ganhou uma política permissiva;
  - o teste de cobertura de rotas passou a incluir o id de conversa.

## Verificação (ramo integrado)

- **Unitários:**
  - Gateway: 156 OK em Python 3.12 e 3.13 (commit 06431c6).
  - `ops`: Guardian stream, Design System, motores de construção (91), BTP, leitores de ficheiros, alternativa de imagem, APS, KB e Tigris, todos OK.
  - `test_stair_engine_cp` não tem testes descobertos pelo `unittest`, tal como no PR #3.
- **Regressão de contentor (Ollama SIMULADO):**

| Teste | Resultado |
|---|---|
| Guardian | 14/14 |
| admin_keys | 94/94 |
| parity | 31/31 |
| phase2 (stub v2, como no PR #1) | 48/49 |
| dashboard_ui (Chrome real) | 30/30 |
| auth_ui (Chrome real) | 11/11 |
| clone | rc=0 |

  A falha da phase2 é o caso conhecido do upload acima de 12 MB, que dá 413. Com o stub v1, a phase2 falha também no betão, porque esse stub não responde ao esquema de concordância do PR #1. É esperado e foi assim que o PR #1 foi validado.

- **Inferência real** (pesos reais em CPU, através do adaptador de desenvolvimento, num runtime que não é de produção):
  - streaming: 11/11, com o primeiro token em 0,11 s;
  - conversas: todas as verificações passam (contexto, ramos, isolamento entre chaves, modo engenharia 46,224 m³, cancelamento interrompido no runtime, reinício).
- **Gate B completo** (`docs/engineering/phase2/tools/run_gate_b_regression.sh`, Python 3.13, commit 06431c6):

| Suite | Resultado |
|---|---|
| test_p2 | 119 OK |
| parity | 31/31 |
| phase2 | 48/49 (o mesmo caso 413) |
| worker | 15/15 |
| worker_cancel | 5/5 |
| admin_keys | 94/94 |
| admin_persist | 10/10 |
| guardian | 14/14 |
| channels | rc=0 |

  A primeira execução (c9caf77) falhou em `channels`. A sonda de contrato de rotas tratava o 201 de `POST /v1/conversations` (corpo vazio cria uma conversa com valores por defeito) como rota morta. O código estava correto; a sonda passou a aceitar 201 (`aurora_unified/channels.py`).
- **Manifesto de integridade:** `sha256sum -c ops/integrity_manifest.sha256` sem diferenças. As 28 entradas desatualizadas (a maioria já o estava nos ramos dos PRs) e as alterações posteriores de `orchestrator.py` e `channels.py` foram regeneradas a partir do conteúdo da árvore. Isto **não** é uma aprovação do conteúdo: o proprietário deve rever o diff antes de aceitar o manifesto novo.
- **Evidência:** `docs/universal/evidence/integration/` (inclui `gate_b_06431c6/` e `gate_b_trial_pr2/`).

## PR #2 (`claude/construction-360`, rascunho): ensaio

- Merge de ensaio sobre este ramo num ramo **local** (`trial/integ-pr2`, sem push): sem conflitos (`app.py`, `aua_defs.py` e `orchestrator.py` juntaram-se automaticamente).
- Unitários do gateway com o PR #2: 374 OK, 2 ignorados (Python 3.12).
- Gate B com o PR #2: os mesmos resultados da tabela acima (test_p2 sobe para 122 OK).
- O PR #2 continua em rascunho e não foi incluído neste ramo. Se o proprietário o quiser, o merge é direto. Só o manifesto precisa de ser regenerado para os quatro ficheiros que mudam.

## Pontos em aberto registados

- **Ordem de merge:** o `COORDINATION.md` (a1f65db) define papéis e propriedade dos ficheiros, mas não define uma ordem para estes PRs. A ordem usada aqui foi #3 → #4 → #1 → universal. É uma escolha técnica minha, não uma regra do repositório.
- **`deterministic` entre passos:** o F02 do PR #1 apaga a marca `deterministic` entre passos. Os passos `calc` e `btp` do PR #3 produzem resultados determinísticos que o chat composto usa. Resolvi isto com uma exceção restrita: um passo `chat` logo a seguir a um passo determinístico concluído recebe o resultado como facto declarado, e a resposta final fica `deterministic=False` com `deterministic_parts`. Precisa de confirmação do autor do F02.
- **`dtu_plomberie.py`:** `aurora_unified/cp_engines/construpilot_lote2.py` importa `dtu_plomberie`, do colaborador (PR #3). As instruções desta missão proíbem usar os `dtu_*.py` da ConstruPilot. O ficheiro não foi removido nem alterado, porque é trabalho do colaborador. A decisão cabe ao proprietário.
- **Autodesk (APS) e Tigris:** as credenciais **não** vêm só do ambiente. `aurora_unified/aps_md.py` lê o ficheiro `aurora-run/secrets/aps.env` (ou `AUA_APS_FILE`). `aurora_unified/tigris_store.py` lê `C:\temp\aurora-run\secrets\tigris.env` (ou `AUA_TIGRIS_ENV`). Os scripts `ops/construction/benchmarks/{aps,tigris}_setup.py` gravam esses ficheiros a partir de valores introduzidos pelo utilizador. Sem ficheiro e sem variáveis, nada é enviado: os testes `ops/test_aps_md.py` e `ops/test_tigris_store.py` confirmam isso com ficheiros temporários. Nada disto foi executado contra os serviços reais. Guardar segredos num ficheiro em claro, fora do repositório, é uma decisão do proprietário.
- **CI:** a API de check-runs devolveu uma lista vazia para os PRs. Não há resultados de CI remotos a citar. Todos os resultados acima foram obtidos localmente, neste contentor.
- **Evidência reexecutada em 779e828:** a revisão independente apontou que `ops`, `dashboard_ui`, `auth_ui` e o ensaio de clone eram anteriores a c9caf77. A reexecução encontrou 7 erros em `ops/test_aps_md.py` e `ops/test_file_readers.py`. As classes `Run` falsas destes testes (PR #3) não tinham `policy`, que o `s_readfile` passou a exigir. Corrigido só nos testes, com uma política que permite tudo (como em `test_image_fallback`). Resultado final: todos os ficheiros `ops/test_*.py` OK (`test_stair_engine_cp` sem testes descobertos, como no PR #3), `dashboard_ui` 30/30, `auth_ui` 11/11, clone rc=0. Logs: `docs/universal/evidence/integration/rerun_779e828/`.
- **Revisão independente:** a ronda do Advisor sobre a integração apontou o caminho de dimensões do betão sem as verificações do F02 e o `readfile` sem escopo. Ambos foram corrigidos (c9caf77), com testes. A identidade do modelo revisor não está confirmada nesta sessão, por isso o estado formal da revisão é **REVIEW_PENDING**.

## Para o proprietário

- Rever este ramo e decidir a ordem de entrada em `main`. O merge deve ser feito pelo proprietário.
- Os scripts do PR #3 que contratam GPU, usam o Tigris ou enviam modelos à Autodesk entram no código, mas **não foram executados** e precisam de autorização própria.
- O Core e o Guardian mudaram. Precisam de revisão antes de irem para o Acer.
