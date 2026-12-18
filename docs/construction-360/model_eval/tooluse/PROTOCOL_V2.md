# Protocolo v2 de utilização de ferramentas: registo prévio (Fase V)

**Este ficheiro, `run_tooluse_v2.py` e `cases.tooluse.heldout.v1.json` ficam em commit antes de qualquer execução v2.** Uma alteração depois de ver resultados é documentada aqui e obriga a voltar a correr os braços afetados. Os resultados v1 (`results_p4/`) não são substituídos.

## Hipótese a testar
Formulada no `REPORT_P4.md`: a falha de argumentos (1/8 no melhor modelo) deve-se sobretudo à **interface** (contratos descritos em prosa) e não só ao tamanho do modelo.

## O que mudou no produto (independente da avaliação)
- `aurora_unified/input_schema.py` é um validador de um **subconjunto** de JSON Schema, só com biblioteca padrão. Palavras-chave fora do subconjunto dão erro: nunca são ignoradas.
- `input_schema` foi acrescentado a 6 contratos (sala, cofragem, vãos, movimentos de terras, cobertura, orçamento).
  - **O esquema não decide a aceitação**: o motor continua a ser a autoridade.
  - O esquema descreve a ferramenta e explica recusas campo a campo.
- Os testes de desvio estão em `tests/test_p5_input_schema.py`:
  - **nenhuma rejeição falsa** em todas as entradas que os motores aceitam (golds e casos do benchmark determinístico);
  - 19 das 20 recusas gravadas na Fase IV recebem erros com caminho exato;
  - a recusa em falta é uma regra entre dois campos (`unit_mismatch`), que fica para a mensagem do motor.

## Braços (cada braço acrescenta uma variável)
| Braço | Descrição das ferramentas | Volta de reparação | Decodificação |
|---|---|---|---|
| 0 | prosa (exatamente v1) | v1 (recusa em JSON) | livre |
| A | `input_schema` | v1 | livre |
| B | `input_schema` | campo a campo (caminho, o que se espera e a mensagem do motor) | livre |
| C | `input_schema` | campo a campo | **gramática** a partir de **uma união** de todas as ferramentas, incluindo `ask_clarification` e `answer` |

- **No braço C**, a união mantém possível perguntar e recusar. Uma gramática restrita à ferramenta esperada forçaria a invenção de valores e inflacionaria a taxa de argumentos pela razão errada.
- **Braço 0 sobre os casos v1:** é uma verificação de determinismo. Deve reproduzir `results_p4` (mesmo modelo, temperatura 0, seed 0). Uma diferença é reportada, não corrigida.

## Casos
- `cases.tooluse.v1.json` (12 casos, **inalterado**), designados "vistos": o executor conhece as respostas da Fase IV.
- `cases.tooluse.heldout.v1.json` (12 casos novos): 8 de motor, 3 de informação em falta e 1 fora de âmbito.
  - Os pedidos foram escritos para casos do benchmark determinístico (`cases.v0.json` / `cases.p3.json`), cujos **oráculos existiam antes deste trabalho**.
  - Os valores e o `gold_input` foram copiados desses casos.
  - Foram verificados com `--check`: todos os golds são aceites pelos motores, dão os valores esperados e validam no esquema.
- **Os resultados reportam-se separados**: vistos e de controlo.

## Avaliação (inalterada em relação à v1)
- Usa-se a `grade()` do `run_tooluse.py` sem alterações.
- **Passa** quando o pipeline aceita os argumentos do modelo **e** todos os valores esperados coincidem exatamente.
- Para cada braço reportam-se, além de "passa": `selection_rate`, `args_contract_rate`, `result_correct`, `repaired`, `clarification_ok`, `guessed_with_engine`, `decline_ok`, `computed_without_engine` e `truncated`.

## Execução
- Modelos: os 3 GGUF Q4_K_M da Fase IV (Qwen3-4B, Granite-3.3-2B, Qwen2.5-1.5B).
- Execução **real em CPU** (llama-cpp-python 0.3.38): `n_ctx` 8192, temperatura 0, seed 0.
- `max_tokens` 900 (700 na v1). O esquema torna as chamadas mais longas, e a truncagem é reportada.
- Ordem: braços 0, A, B e C para cada ficheiro de casos e para os 3 modelos.
- Cada `SUMMARY.json` regista os hashes dos casos, do prompt e do harness, o HEAD e se a árvore tinha alterações.

## O que NÃO se afirma antecipadamente
- O esquema **não resolve a invenção de valores**: na v1, 0/3 modelos pediram esclarecimento.
  - A alavanca para isso é uma verificação determinística de **ancoragem**: cada `{value, unit}` tem de ser rastreável até ao texto do pedido.
  - Será um braço **separado e registado depois** (D), com falsos positivos esperados, por exemplo zeros do contorno e contagens.
- Um resultado em 12 casos com modelos pequenos em CPU **não** prediz o comportamento dos candidatos para GPU. Serve para comparar braços entre si.

## Alteração 1 (2026-12-04): o braço C não arrancou. Correção feita antes de qualquer resultado do braço C
- **O que aconteceu:**
  - Na primeira execução, o braço C terminou com `segfault` (rc 139) **antes de gerar qualquer resposta**.
  - O llama.cpp recusou a gramática: "grammar recursion depth limit exceeded (max 256)".
  - A causa está na forma como o conversor de JSON Schema para GBNF trata `maxItems`: expande-o em opcionais aninhados. Os limites de 200 a 2000 elementos de algumas listas chegavam a uma profundidade de 1999.
  - O `--check` não detetou o problema, porque só construía o objeto da gramática e não a analisava.
- **O que muda:** a correção aplica-se **só à gramática** do braço C (`union_schema(..., for_grammar=True)`).
  - Retira-se `maxItems`, o que torna a gramática mais permissiva do que o esquema.
  - `\s` passa a escrever-se `[ \t\n\r]`. Este segundo erro de arranque foi encontrado num teste de fumo com um modelo real: o conversor gerava um escape que o llama.cpp recusa.
  - O esquema, a volta de reparação e o motor continuam a impor os limites.
  - O `--check` passou a medir a profundidade (15 depois da correção; o limite é 256).
- **O que não muda:**
  - o prompt dos braços 0, A, B e C;
  - os casos;
  - a `grade()`;
  - a lógica dos braços 0, A e B.

  Os braços 0, A e B que já correram não são repetidos: o código que executam é o mesmo, mas o `harness_sha256` registado nesses `SUMMARY.json` é o anterior a esta alteração.
- **Execução interrompida:**
  - A execução em segundo plano atingiu o limite de 2 h a meio de B/vistos, com Qwen3 e Granite completos.
  - Só falta o Qwen2.5 em B/vistos. Corre à parte, em `results_v2/B_seen_qwen25/`, e o relatório junta os dois resumos de forma explícita.

## Correção à alteração 1 (2026-12-04)
- `results_v2/B_seen/` **não tem `SUMMARY.json`**, porque a execução foi interrompida antes de o escrever. A frase "junta os dois resumos" está errada.
- As métricas do Qwen3 e do Granite em B/vistos são **recalculadas a partir dos ficheiros de linhas** e assinaladas como recalculadas.
- O `harness_sha256` dessas duas execuções **não foi registado**. Foi **reconstruído**: `git show c30a0c8:.../run_tooluse_v2.py | sha256sum` = `7231ef547ec741dd…`.
  - É igual ao valor registado em `0_heldout`, `A_heldout`, `B_heldout` e `A_seen`.
  - O ficheiro não mudou entre c30a0c8 e 1172fa5.
- **O braço 0 sobre os casos vistos ainda não correu** (verificação de determinismo prometida acima). Corre depois do C, com o mesmo harness. O `git_head` registado será outro, mas o código do braço 0 é o mesmo.

## Braço D: ancoragem (registado antes de qualquer execução D)
- **Ficheiro:** `run_tooluse_v2d.py`, separado para não alterar o harness dos braços 0, A, B e C enquanto correm.
- **Definição:** D = C + **uma volta de ancoragem**.
  - Se a primeira chamada do modelo for a um motor e `grounding.ground(pedido, argumentos)` encontrar valores numéricos sem rasto no pedido, essa chamada não é executada.
  - O modelo recebe uma volta que lista esses campos e diz: não inventes valores; pergunta o que o utilizador não deu, ou corrige o valor para o que está escrito.
  - A resposta substitui a primeira chamada **e é executada mesmo que continue sem ancoragem**. O D é um **empurrão, não um bloqueio**, e isso é reportado em `ungrounded_engine_call_executed`.
  - Depois aplica-se a `grade()` v1 sem alterações.
- **`grounding.py` antes do registo:** retirou-se `no` das palavras de ausência.
  - Em português, "no" é a contração "em + o" (por exemplo "no piso") e ancorava qualquer 0 inventado. Afetava T03, T04 e T09.
  - Os testes `test_p5_grounding` continuam a passar.
  - O hash do `grounding.py` fica no `SUMMARY.json`.
- **Métricas acrescentadas:**
  - `grounding_triggered`: nos casos de motor é custo ou alarme falso; nos casos de informação em falta é o efeito pretendido;
  - `changed_after_grounding`;
  - `ungrounded_engine_call_executed`;
  - `asked`: a ferramenta é `ask_clarification`, sem exigir palavra-chave. A `clarification_ok` v1 exige uma palavra de `missing_any` na pergunta, e o modelo pode perguntar em inglês;
  - `first_raw`, para **emparelhar o D com o C caso a caso**. A primeira volta é o mesmo pedido, e uma diferença é não determinismo, que se reporta.
- **Limites declarados antes de correr:**
  - **Vistos (T08–T11):** a ancoragem foi desenvolvida sobre as repetições T08–T11 da Fase IV, por isso o D sobre os casos vistos é **dentro da amostra**. Só H09–H11 são controlo.
  - **H11 (falta a unidade das coordenadas):** as unidades não são verificadas (são interpretação), por isso **o D não pode ajudar por construção**.
  - **H09 (falta a inclinação):** uma inclinação inventada igual a um número do pedido (30) passa a ancoragem.
  - **H10 (falta a sobrelargura):** um 0 inventado é detetado, porque o pedido não tem palavra de ausência.
  - **Ausência global:** uma palavra de ausência em qualquer parte do pedido ancora todos os zeros.
- **Ameaça à validade do braço A:**
  - Os esquemas e os casos de controlo foram escritos pelo mesmo executor.
  - Os esquemas não têm `examples`. Os únicos números nas descrições são genéricos: 0, 1, 2, 3, 4, 6, 1000 e 4217 (o ISO 4217).
  - Nenhum reproduz um `gold_input` de controlo.
- **Ordem de execução:** C (a decorrer), depois 0/vistos, depois D/controlo e D/vistos, com os 3 modelos.

## Alteração 3 (2026-12-05): esquema alterado depois dos resultados
- **O que mudou:** depois de toda a execução v2, `$defs.source` passou a aceitar texto em todos os contratos (`REPORT_V2.md` §7, commit e4a42ea).
  - O motor já aceitava esse formato e classificava os valores como `unverified`.
  - O prompt mudou de 11964 para 12132 caracteres.
- **Ligação dos resultados:** **`results_v2/` pertence ao prompt anterior**, cujos hashes estão em cada `SUMMARY.json`.
- **Sem nova execução:** os braços A–D **não foram repetidos** com o esquema novo. Os números do relatório referem-se ao esquema antigo.
- **Condições para qualquer execução futura,** registadas aqui:
  1. **Base nova:** o braço A gravado deixa de ser base válida. Um braço novo tem de incluir o seu próprio A com o mesmo esquema e no mesmo registo.
  2. **Novo conjunto de controlo:** H01–H12 **já não são de controlo**, porque as suas falhas foram lidas e usadas no desenho (verificação de unidades, corrigir antes de perguntar). Antes de mudar o texto do empurrão, é preciso escrever um conjunto novo **com muitos mais casos de informação em falta**: a afirmação sobre a ancoragem assenta em 2 casos detetáveis por modelo.
  3. **Teste de fumo da gramática:** o `--check` não prova que a gramática é aceite pelo llama.cpp. Antes de qualquer braço com gramática, repete-se o teste de fumo com um modelo real.
  4. **Terceira opção no empurrão:** omitir um campo opcional inventado (por exemplo a folga de aro no T04), além de perguntar ou corrigir.
  5. **Classe de evidência:** passa a registar-se a classe de evidência das chamadas aceites, para que aceitar `source` em texto não esconda uma perda de rastreabilidade.
