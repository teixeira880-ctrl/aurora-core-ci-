# Consultas ao Advisor — Fase II

O executor implementa; o Advisor revê de forma independente, com acesso ao registo completo da sessão.
- No registo, as respostas do Advisor ficam cifradas. Abaixo resume-se o conteúdo e **o que mudou por causa de cada consulta**.
- Nenhuma aprovação foi simulada: o Advisor recomenda; quem aprova é o utilizador.

Horas tiradas do registo da sessão (UTC).

## Consulta 1 — antes da implementação (2026-12-04 01:25:26)

- **Momento.** Depois do pedido da Fase II (01:22) e de 9 comandos de orientação, só de leitura. Antes de qualquer escrita: a primeira, `tools/run_baseline.sh`, foi às 01:28. Houve, portanto, consulta **antes** de a implementação começar.
- **Conteúdo.** Cifrado no registo. O que segue foi **reconstruído a partir das notas da sessão**, não da resposta literal.
- **Efeitos registados (reconstruídos):**
  - **F03.** Foram identificados contornos adicionais e ambos foram fechados com testes:
    - `options.engines` do cliente substituía a cadeia forçada de `/v1/images/analyze` (`test_client_chain_cannot_replace_forced_image_chain`);
    - um ficheiro `.txt` com âmbito `documents` levava a chat (`test_documents_key_cannot_chat_through_text_file`).
  - **Ordem dos commits.** Um commit por constatação, cada um com os seus testes (F01 → F03 → F02). Depois, repetir a referência completa e as sondas, e voltar a consultar antes do relatório.

## Consulta 2 — antes do relatório do gate (02:01:45)

Momento: depois dos 4 commits de implementação (01:34–01:40), da referência «depois» e das sondas. Conteúdo transcrito pelo executor a partir da resposta recebida na sessão.

Pedidos e o que foi feito:

1. **Vetores de `/v1/calculations` que passaram de 200 a 400.**
   - Foram repetidos com confirmação e dão o valor exato esperado.
   - Os chamadores no repositório foram verificados (Dashboard 100×10, `control.py` 240×18, testes 10×10), todos dentro dos limites.
   - O tema foi registado como decisão pendente do utilizador.
2. **Caso «confirmação + resposta antiga do LLM».** Novo teste e caso na sonda; resultado `llm_disagreement`, nunca 43,2.
3. **Testes não executados.** Os 5 scripts que precisam de uma instalação viva foram declarados como NÃO EXECUTADOS. As listas de modelos fixas foram verificadas por grep. Essa verificação não detetou o efeito em `server/admin_api.py:144`, só encontrado na consulta 3.
4. **Desempenho.** A sonda C foi repetida 3× por lado. Os intervalos sobrepõem-se e não há diferença mensurável.
5. **F01.** Os limites ficaram explícitos: não abranda a adivinhação; atrás do túnel não há isolamento sem configuração externa; os bloqueios não ficam no ledger.
6. **Relatório.** Remediação das chaves existentes (sem as alterar), etiquetas SIMULADO e falhas preexistentes mantidas como abertas.

**Recomendação registada:** *«Gate A can be presented once 1–3 are resolved; do not start Stage B.»*

## Consulta 3 — revisão do relatório publicado (02:07:02, depois do commit `c815993`)

Pedidos e o que foi feito:

1. **Efeitos de `aurora-vision` não testados.**
   - Novo teste `test_vision_alias_is_not_a_chat_or_embedding_model`: chat (com e sem streaming), responses, messages, embeddings e tarefa de chat dão todos 4xx, com zero pedidos ao Core ou ao worker.
   - `/v1/models` não lista o alias (inalterado).
   - O texto de integração em `server/admin_api.py:144` passaria a anunciá-lo como modelo de chat. Foi corrigido e coberto por `test_integration_text_lists_only_chat_models`.
2. **«Todos os caminhos» mais forte do que os testes.**
   - Tabela caminho → teste acrescentada ao QUALITY_GATE_A §3.
   - `test_every_route_has_an_explicit_rule` enumera `app.routes`: cada rota tem regra, e só as 4 sondas públicas dispensam âmbito.
   - `test_unknown_route_is_denied` cobre rotas desconhecidas.
   - `test_documents_route_chain_is_checked_per_step` cobre a cadeia escolhida pelo cliente em `/v1/documents/analyze`.
3. **Log de 48 testes em vez de 49.** A evidência foi regenerada no commit indicado no relatório.
4. **ADVISOR.md factual.** Horas e momentos tirados do registo; o conteúdo da consulta 1 está marcado como reconstruído.

- **Não bloqueante.** `admin_keys_test` e `parity_test` continuam por executar (precisam de uma instalação viva). Ficam nomeados no relatório como cobertura em falta do código alterado.
- **Recomendação registada:** *«Gate A is presentable once 1–4 are done.»*

## Consulta 4 — revisão depois das correções da consulta 3 (02:20:57, depois do commit `36166b1`)

Pedidos e o que foi feito:

1. **«Nada determinístico sem validação» só estava testado para entrada em texto.**
   - Foram percorridos todos os locais que podem pôr `deterministic: true` (lista no QUALITY_GATE_A §3, F02).
   - O caminho por ficheiro (`document → extract:concrete → concrete`) já estava protegido e passa a ter testes.
   - **Encontrado e corrigido um defeito real de agregação:** a flag e o resultado de um passo passavam para o passo seguinte da cadeia. `["concrete","chat"]` devolvia o chat como determinístico; `["table","concrete"]` com abstenção mantinha `true` e o resultado antigo.
   - Os testes foram reproduzidos a falhar antes da correção (commit `77cefb2`).
2. **Relatório desalinhado da evidência.**
   - Toda a evidência «depois» foi regenerada em `77cefb2`.
   - Os valores dependentes de tempo passam a ser apresentados como aproximados e intervalos.
   - `COMMIT.txt` indica as exceções (desempenho e `extra_tests` em `dad5b7e` contra `1189e46`).
   - O DECISIONS.md e a linha de diffstat foram corrigidos.
3. **Fecho.**
   - **Ramos verificados com `git ls-remote`:** `main` = `ac6ce63` (igual ao `origin/main` local; não alterado) e `audit/project-absolute` = `3a42fe7` (preservado).
   - **Modelo do Advisor.** A sessão não permite verificar que modelo serve a ferramenta Advisor; a ferramenta não expõe essa informação. Fica registado como **não verificado**. Por regra da sessão, não se escrevem identificadores de modelo no repositório.

**Recomendação registada:** *«Gate A is presentable once 1 and 2 are done.»*

## Consulta 5 — antes de fechar a decisão de plausibilidade (aprovação condicional do Gate A)

Pedidos e o que foi feito:

1. **Não inventar uma camada de rejeição.** A fronteira de rejeição do endpoint tipado é o contrato do Core (`server/lab_v6.py` `Volume`), e não um limite novo de dígitos ou magnitude. A exatidão passa a ser detetada com o sinal Inexact da mesma fórmula e é comunicada como aviso. **Aceitação:** a sonda A repetida dá estado e valor iguais ao estado anterior à Fase II.
2. **Texto livre.**
   - Teste parametrizado: nenhum código de abstenção é levantado pela confirmação, incluindo o LLM a ler 180 mm como 180 cm.
   - «Laje e betonilha» não recebe a faixa larga.
   - As faixas estão rotuladas como heurística da Aurora.
   - Um cliente que confirma sempre anula a proteção: fica como risco residual.
3. **Compatibilidade.** `confirm_out_of_range` e `out_of_range_confirmed` mantêm-se. As asserções alteradas estão listadas (QUALITY_GATE_A §9.1). A §6.1 foi marcada como substituída.
4. **Outros pontos do fecho.**
   - Cabeçalhos com vários valores → par.
   - Ferramenta de migração só de leitura, baseada em uso observado.
   - Verificado o que o supervisor arranca, antes de mexer no gateway legado.
   - Launcher para os testes pendentes, sem editar os testes.
5. **Etapa B.** Antes da consulta de arquitetura: localizar onde se perdem os 29 s, chamando o Core diretamente, e instrumentar o tempo em fila e o tempo de execução num commit próprio.

**Recomendação registada:** *«the plausibility decision can close once point 1 is resolved and point 2 is tested»*. Ambos estão feitos.

## Identidade do Advisor

A ferramenta usada chama-se `advisor`. A sessão descreve-a como «um modelo revisor mais forte». **Não consigo verificar tecnicamente que modelo a serve**, por isso não lhe atribuo identidade (pedido §13).

## Consulta 6 — Etapa B, antes de escolher a arquitetura (depois do commit `ad230a6`)

- **Levado ao Advisor.**
  - A localização do F04: o cálculo direto ao Core também espera (19 020 ms em fila).
  - As medições «antes» da primeira versão da ferramenta.
  - A proposta: classes no Guardian, lane de cálculo, worker, registo de recursos e disjuntor.
- **Recomendações e o que mudou:**
  1. **Classes por rota, nunca por cabeçalho; desconhecidas → inferência; leases só na inferência; chaves antigas do estado mantidas.** Implementado assim (`ROUTE_CLASS`, teste de rotas parecidas).
  2. **`MAX_READERS=16` acoplava as classes.** Passou a `max_readers` por classe.
  3. **Limites encadeados:** classe `compute` do Core ≥ lane de cálculo do gateway. Teste `test_gateway_calc_capacity_fits_inside_core_compute_class`.
  4. **A ferramenta de benchmark tinha defeitos que invalidavam conclusões.** Eram sondas com n = 2–9, rajadas únicas, 503 sem camada, nenhuma verificação de resultados cruzados, sem medida de sobreposição e um cenário F04 diferente do da auditoria. Ferramenta reescrita. A primeira medição «antes» foi arquivada como **substituída** (`before_superseded_tool_v1/`) e não é citada.
  5. **O commit de instrumentação não estava testado no Guardian.** Corrida da suite do Guardian (14/14) e da referência antes de construir em cima.
  6. **A razão da VRAM não tinha fonte.** Passou a ser apresentada como inferência, citando os comentários do Guardian.
  7. **Metas fixadas antes da medição «depois».** Ficaram em `BENCHMARK_TARGETS.md`, no commit `7c3a22d`, antes de qualquer alteração de arquitetura.
  8. **Isolamento de admissão ≠ isolamento de execução.** Os handlers bloqueantes foram verificados e o limite está documentado (CONCURRENCY_ARCHITECTURE §4).

## Consulta 7 — depois da primeira fatia e dos benchmarks (depois do commit `14d6537`)

- **Veredicto.** A fatia faz o que diz (F04, sondas mistas, modelo pendurado e em baixo, cancelamento). A inferência ficou em 1.
- **Lacunas apontadas e o que mudou:**
  1. **Regressão completa sobre a HEAD.** O `Scheduler` tinha sido reescrito sem nova corrida. Feita: Guardian 14/14, `admin_keys` 94/94, `admin_persist` 10/10, `parity` 31/31, `channels` 39/39, `phase2_test` igual ao Gate A e referência inalterada (`evidence/stage_b/regression_slice1/`).
  2. **O worker não tinha referência verde.** Os testes foram postos a correr. O tesseract foi instalado **no contentor**, não no Acer. Resultado: 14/1, igual a `main`; a falha `pdf.search` é preexistente. Cancelamento 5/5.
  3. **O resumo omitia linhas desfavoráveis.** Passaram a ser reportadas: cálculo a 100 clientes, p99 misto e sobreposição no Core (BENCHMARK_RESULTS).
  4. **O colapso a 100 clientes podia vir do gerador de carga.** Repetido com backoff: 64 clientes, 0 % de erros; 100 clientes, 17 % de 503, só da lane de cálculo.
  5. **Cenários novos.** Isolamento inverso, `/v1/tasks` (encontrou o acoplamento S4, entretanto corrigido), texto livre com o modelo pendurado, tempo até falhar e recuperação, e fugas de permissões (0 respostas 200 em 136 pedidos sem âmbito).
  6. **Forma da segunda fatia.** Medir «antes» o worker, separar as duas camadas, manter a CPU a 1 e tornar o estado por classe. Implementado assim.

## Consulta 8 — antes de concluir o Gate B (depois do commit `5bc3aa9`)

Ver QUALITY_GATE_B §8, onde estão as constatações e as alterações feitas na sequência da consulta.

## Correspondência com os pontos de consulta pedidos (§13 do pedido da Etapa B)

| Ponto pedido | Consulta | Nota |
|---|---|---|
| Antes de escolher a arquitetura | 6 | — |
| Depois da separação das cargas | 7 (fatia 1: Guardian, lane de cálculo, tarefas) | A fatia 2 (classes do worker) foi desenhada com a recomendação 6 da consulta 7, mas **só foi revista depois de implementada, na consulta 8** |
| Depois dos componentes críticos | 8 | O contrato de recursos (`compute_resources.py`) e o F18 só foram revistos na consulta 8 |
| Depois dos benchmarks | 7 (fatia 1) e 8 (finais) | — |
| Antes do Gate B | 8 | — |

Foram feitas três consultas para cinco pontos. Os pontos 3 e 4 juntaram-se à consulta 8, o que é uma limitação deste registo.

## Consultas da Fase I

As 3 consultas de 2026-12-03 (20:05, 20:22 e 20:36) pertencem à auditoria e estão em `docs/audit/project-absolute/13-ADVISOR.md`.
