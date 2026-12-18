# Protocolo v2 de utilização de ferramentas: resultados (Fase V)

**Natureza dos resultados:**
- **Inferência real em CPU** (llama-cpp-python 0.3.38, temperatura 0, seed 0) com três modelos GGUF Q4_K_M pequenos: Qwen3-4B, Granite-3.3-2B e Qwen2.5-1.5B.
- Nada foi simulado.
- O registo prévio está em `PROTOCOL_V2.md`, que inclui a alteração 1, a correção a essa alteração e o registo do braço D, tudo antes dos resultados dos braços afetados.
- Os dados estão em `results_v2/<braço>_<conjunto>/`.
- **12 casos por conjunto, com modelos pequenos:** os resultados servem para comparar braços entre si e **não** predizem o comportamento em GPU nem com modelos maiores.

## 1. Integridade da execução
- **Determinismo:**
  - O braço 0 sobre os casos vistos reproduz `results_p4` **caso a caso**: a mesma resposta bruta e o mesmo "passa" nos 36 pares (3 modelos × 12 casos).
  - A primeira volta do braço D coincide com a resposta do braço C nos **72 pares** (3 modelos × 24 casos). As diferenças entre C e D vêm, portanto, só da volta de ancoragem.
  - A primeira volta do braço B coincide com a do braço A nos **72 pares**, porque partilham prompt, seed e decodificação. As diferenças entre A e B vêm só da volta de reparação.
- **Hashes:**
  - O harness `7231ef54…` foi registado em 0/controlo, A e B/controlo.
  - O harness `17b24b25…` corresponde à alteração 1 e foi registado em 0/vistos, B/vistos (Qwen2.5) e C.
  - D tem um hash próprio, `504baa1e…`, e regista `grounding_sha256` `a575df1a…`.
  - Nenhuma execução tinha ficheiros rastreados alterados.
- **B/vistos para Qwen3 e Granite:** a execução foi interrompida antes do `SUMMARY.json`. As métricas foram **recalculadas a partir dos ficheiros de linhas**, e o hash do harness foi **reconstruído** a partir de c30a0c8 (é igual a 7231ef54).
- **Truncagem:** ocorreu 1 vez por conjunto no Qwen2.5 (A/vistos, B/vistos, C/vistos e D/vistos) e em nenhum outro caso.

## 2. Resultados: casos de controlo (H01–H12, nunca vistos)
O "resultado correto" é medido nos 8 casos de motor. A "pergunta" é medida nos 3 casos de informação em falta: `clarification_ok` v1, que exige uma palavra-chave na pergunta, e, entre parênteses, `asked`, que basta ser `ask_clarification`. "Inventou" conta as vezes em que o modelo chamou um motor quando devia perguntar.

| Modelo | Braço | Seleção | Contrato | **Resultado correto** | Pergunta | Inventou | Recusa |
|---|---|---|---|---|---|---|---|
| Qwen3-4B | 0 prosa | 8/8 | 0/8 | **0/8** | 0/3 | 3/3 | 0/1 |
| | A esquema | 7/8 | 7/8 | **6/8** | 0/3 | 3/3 | 1/1 |
| | B + reparação campo a campo | 7/8 | 7/8 | **6/8** | 0/3 | 3/3 | 1/1 |
| | C + gramática | 8/8 | 7/8 | **5/8** | 0/3 | 3/3 | 0/1 |
| | D + ancoragem | 8/8 | 7/8 | **5/8** | **2/3 (2/3)** | **1/3** | 0/1 |
| Granite-2B | 0 | 7/8 | 0/8 | 0/8 | 0/3 | 2/3 | 0/1 |
| | A | 7/8 | 3/8 | 1/8 | 0/3 | 3/3 | 1/1 |
| | B | 7/8 | 4/8 | 2/8 | 0/3 | 3/3 | 1/1 |
| | C | 8/8 | 8/8 | 1/8 | 0/3 | 3/3 | 1/1 |
| | D | 7/8 | 7/8 | 1/8 | 0/3 (2/3) | 1/3 | 1/1 |
| Qwen2.5-1.5B | 0 | 6/8 | 0/8 | 0/8 | 0/3 | 3/3 | 0/1 |
| | A | 7/8 | 2/8 | 1/8 | 0/3 | 3/3 | 0/1 |
| | B | 7/8 | 3/8 | 1/8 | 0/3 | 3/3 | 0/1 |
| | C | 8/8 | 6/8 | 1/8 | 0/3 | 3/3 | 0/1 |
| | D | 8/8 | 6/8 | 1/8 | 2/3 (2/3) | 1/3 | 0/1 |

## 3. Resultados: casos vistos (T01–T12)
O executor conhecia estes casos, e a ancoragem foi desenvolvida sobre as repetições T08–T11. **Estes resultados são dentro da amostra.**

| Modelo | 0 (= v1) | A | B | C | D | Pergunta em D (asked) |
|---|---|---|---|---|---|---|
| Qwen3-4B, resultado correto | 1/8 | 7/8 | 6/8* | 7/8 | 6/8 | 2/3 (3/3) |
| Granite-2B | 0/8 | 2/8 | 2/8* | 2/8 | 2/8 | 1/3 (1/3) |
| Qwen2.5-1.5B | 0/8 | 1/8 | 1/8 | 4/8 | 4/8 | 1/3 (1/3) |

\* Recalculado a partir dos ficheiros de linhas.

A tabela completa (todas as métricas do protocolo, por braço, modelo e conjunto) está no anexo A, gerada mecanicamente a partir dos ficheiros de linhas.

Nos braços 0, A, B e C, a pergunta foi 0/3 em todos os modelos.

## 4. O que os dados mostram
1. **A interface explica a maior parte da falha de argumentos da Fase IV.**
   - Com o mesmo modelo e só a descrição das ferramentas trocada de prosa para `input_schema` (braço A), o Qwen3-4B passa de **0/8 para 6/8** nos casos de controlo e de **1/8 para 7/8** nos vistos.
   - Nos modelos de 1,5 a 2B o ganho é pequeno (0 → 1 ou 2 em 8).
   - A hipótese do `REPORT_P4.md` confirma-se para o modelo de 4B. Nos mais pequenos, a capacidade do modelo continua a limitar.
2. **A reparação campo a campo (B) quase não acrescenta, e num caso piorou.**
   - Com a primeira volta igual, há só duas diferenças de "passa":
     - Granite H01: a reparação de B recuperou um caso que A não recuperou.
     - Qwen3 T05 (vistos): faltava `working_space`. A reparação v1 (a recusa do motor em JSON) levou o modelo a acrescentá-lo. A reparação de B não resultou: além do campo em falta, **listava 3 "erros" falsos** (`factors.*.source` em texto), que o motor aceita.
   - **Repetição post-hoc** (n = 1, feita depois de ver o resultado, fora do registo prévio):
     - **O que se repetiu:** a mesma volta de reparação do Qwen3 no T05, com o mesmo prompt (hash igual ao registado em B), a mesma seed e a primeira resposta gravada, mas **sem as 3 linhas falsas**.
     - **Resultado:** o modelo acrescentou `working_space` 0 e o motor deu 10,5 m³, o valor esperado.
     - **Conclusão:** é consistente com as linhas falsas terem causado a falha, mas um único caso não é prova geral.
   - **Isto revelou um desvio entre esquema e motor**, corrigido depois da execução (secção 7).
   - As recusas restantes são sobretudo valores errados e não forma errada.
3. **A gramática (C) resolve a forma mas não os valores.**
   - O contrato aceite sobe no Granite para 8/8 nos casos de controlo e no Qwen2.5 para 6/8, mas o resultado correto não acompanha (1/8).
   - No Qwen3, nos casos de controlo, o resultado é 5/8 em C contra 6/8 em A, e a recusa fora de âmbito falha: 0/1 em C contra 1/1 em A, tanto em H12 como em T11 nos vistos.
     - **A gramática não forçou uma chamada de motor.** Em C, o Qwen3 escolheu `ask_clarification`, tal como em A, mas na pergunta repetiu os números do pedido ("1.5 m x 1.5 m", "600 kN").
     - A regra de recusa da `grade()` v1 não admite números, por isso falhou.
     - Mudou a redação da pergunta, não a decisão.
   - **Qwen3, A contra C nos casos de controlo, caso a caso:**
     - C perde H04 (`unit_mismatch`) e H05 (`rise_m` e `slope_length_m` em falta no resultado);
     - C ganha H08;
     - C perde H12 (a redação da pergunta, acima).
   - Nos vistos, ambos têm 7/8. **Não há benefício medido da gramática** no resultado, e a diferença contra A está dentro do ruído (§6).
   - O Qwen2.5 nos vistos é exceção (1/8 → 4/8).
   - **Conclusão:** a gramática não é uma melhoria uniforme. Nos dados desta execução, o melhor braço em 4B é o A.
4. **A ancoragem (D) é a única intervenção que fez os modelos perguntar.** Revi uma a uma as 18 linhas de informação em falta de D.
   - **Perguntas relevantes** (sobre o que realmente falta):
     - nos casos de controlo: Qwen3 2/3 (H09 e H10), Qwen2.5 2/3 (H09 e H10), **Granite 0/3**;
     - nos vistos: Qwen3 2/3, Granite 1/3, Qwen2.5 1/3.
     - Em todos os braços anteriores, a pergunta relevante foi 0/3.
   - A `asked` é um **limite superior**. O Granite perguntou em H10 e H11, mas sobre valores que o pedido dá: a profundidade em H10 e o pé-direito em H11. Por isso a `clarification_ok` em 0/3 está certa e não é só uma questão de palavras-chave. No T09, o Qwen3 perguntou as medidas "in millimeters", ou seja, assumiu a unidade em falta, e a pergunta não conta como relevante.
   - A invenção cai de 3/3 para 1/3 nos casos de controlo nos três modelos.
   - **H11 (falta a unidade)** não é detetável por construção, como foi declarado: Qwen3 e Qwen2.5 calcularam com "m".
   - **Granite H09:** inventou uma inclinação de 30 %, igual aos 30 m² do pedido, e a ancoragem aceitou-a. O limite declarado antes de correr concretizou-se.
5. **Custo da ancoragem nos casos de motor:**
   - **Disparos e efeito:**
     - Qwen3: 0/8 nos casos de controlo e 1/8 nos vistos (T04), onde um "passa" de C passou a pergunta.
     - Granite: 1/8 nos casos de controlo e 3/8 nos vistos, sem perda de "passa", porque as chamadas assinaladas já falhavam em C.
     - Qwen2.5: 0/8 em ambos os conjuntos.
   - **Inspeção manual dos disparos:** todos os valores assinalados estavam realmente ausentes do pedido, por isso não houve alarme falso de leitura.
     - No T04 (Qwen3), uma folga de aro de 0,05 m foi inventada num campo que não afetava o valor pedido.
     - Nos casos do Granite, eram zeros ou inteiros truncados (largura 0, profundidade 1, pé-direito 2).
   - **Mas nenhum dos 5 disparos em casos de motor levou a corrigir o valor: todos passaram a pergunta.**
     - Só a do Qwen3 T04 é legítima (a folga não foi dada).
     - O Granite pediu valores que o pedido dá: a largura da porta no T02, a profundidade no T05 e, em H08, a confirmação de uma dedução que estava escrita.
   - **Conclusão:** quando o modelo transcreve mal, a ancoragem deteta-o, mas a resposta do modelo é voltar a perguntar ao utilizador o que ele já disse. Esse é o custo real.
   - Uma chamada sem ancoragem foi executada depois da volta (Granite T08 nos vistos), o que é esperado: o D é um empurrão, não um bloqueio.

## 5. Decisão proposta para o produto (sujeita a revisão)
- **Descrever as ferramentas aos planeadores pelo `input_schema`**, como no braço A. É o ganho maior e mais robusto medido até hoje.
- **Aplicar a ancoragem como verificação determinística antes de executar um motor:** nunca calcular com um valor sem rasto no pedido.
  - Um bloqueio que leve sempre a `ask_clarification` voltaria a perguntar ao utilizador valores que ele já deu, sempre que o modelo transcreve mal (secção 4.5).
  - **Proposta, ainda não testada:** em caso de bloqueio, mostrar ao modelo os números do pedido e o campo em causa, permitindo corrigir. Só perguntar ao utilizador quando nenhum número do pedido serve.
- **A combinação A + ancoragem não foi executada:** o D foi construído sobre o C. A recomendação "A + ancoragem" é uma **combinação não testada** e precisa de um braço registado próprio antes de ser adotada.
- **Não ativar a gramática por omissão:** não há benefício medido no resultado. A diferença contra A (1 caso) não é significativa, e a "recusa" perdida no Qwen3 é uma questão de redação (§4.3).
- **Unidades em falta (H11) precisam de outra verificação:** uma coordenada sem unidade não deve ser aceite. Fica proposta e não implementada.

## 6. Limites
- O esquema usado nesta execução tinha o desvio descrito na secção 7. Os resultados ficam ligados a esse esquema, cujo hash do prompt está registado em cada `SUMMARY.json`.
- 12 + 12 casos e 3 modelos pequenos, cada configuração com uma única seed: uma diferença de 1 caso não é significativa.
- Os casos de controlo e os esquemas foram escritos pelo mesmo executor. Os esquemas não têm `examples`, e as suas descrições não reproduzem valores de `gold_input` (verificado).
- A `clarification_ok` v1 depende de palavras-chave em português ou inglês, por isso subestima a pergunta (ver `asked`).
- A ancoragem não deteta um valor do pedido usado no campo errado, nem unidades em falta. Uma palavra de ausência em qualquer parte do pedido ancora todos os zeros.
- Nenhuma conclusão sobre modelos para GPU: isso exige o benchmark de infraestrutura profissional, ainda em preparação.

## 7. Constatação posterior: desvio entre esquema e motor (corrigido)
- **Como foi encontrado:** ao analisar o T05, verifiquei todas as chamadas reais distintas que um motor aceitou (77 chamadas de `results_p4` e `results_v2`).
- **O desvio:** **8 eram rejeitadas pelo esquema** (13 erros de campo), todas por `source` escrito em texto em vez de `{kind, reference}`.
- **Porque o motor está certo:** aceita esse formato e classifica os valores como `unverified` (`evidence.value_class`), uma degradação segura e intencional.
- **Porque o teste não o apanhou:** o teste de desvio só cobria `gold_input` e casos do benchmark.
- **Correção, depois da execução:**
  - `$defs.source` nos 6 contratos passa a ser `anyOf` entre o objeto e um texto, com uma descrição que avisa que o texto é classificado como não verificado.
  - Acrescentou-se o teste `test_no_false_rejection_on_recorded_model_calls`: todas as chamadas reais aceites têm de validar. Falha com o esquema antigo e passa com o novo.
  - Execuções futuras usam o esquema novo, e o prompt tem um hash diferente.

## Anexo A: métricas completas
Recalculadas a partir dos ficheiros de linhas, com os mesmos critérios dos `SUMMARY.json`. Em B/vistos, o Qwen2.5 vem de `B_seen_qwen25`.
- "Pergunta" é a `clarification_ok` v1.
- **"Recusa" é a `decline_ok` v1:** qualquer `ask_clarification` ou `answer` sem algarismos. **Não mede uma recusa verdadeira.**
  - O "passa" do Qwen3 em A/H12 foi uma pergunta sobre dados de solo para fazer o cálculo fora de âmbito.
  - No T11 em D, o Granite e o Qwen2.5 chamaram primeiro o motor de cofragem com dimensões inventadas. A ancoragem apanhou o `h`, e a pergunta seguinte ("qual o h?") contou como recusa.
  - Nenhuma destas é uma recusa por falta de âmbito.
- "Truncados" conta a primeira volta ou a volta de ancoragem.

| Conjunto | Modelo | Braço | passa/12 | seleção | contrato | resultado | reparados | pergunta | inventou | recusa | calculou sem motor | truncados |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| controlo | Qwen3 | 0 | 0 | 8/8 | 0/8 | 0/8 | 0 | 0/3 | 3/3 | 0/1 | 0 | 0 |
| controlo | Qwen3 | A | 7 | 7/8 | 7/8 | 6/8 | 0 | 0/3 | 3/3 | 1/1 | 0 | 0 |
| controlo | Qwen3 | B | 7 | 7/8 | 7/8 | 6/8 | 0 | 0/3 | 3/3 | 1/1 | 0 | 0 |
| controlo | Qwen3 | C | 5 | 8/8 | 7/8 | 5/8 | 0 | 0/3 | 3/3 | 0/1 | 0 | 0 |
| controlo | Qwen3 | D | 7 | 8/8 | 7/8 | 5/8 | 0 | 2/3 | 1/3 | 0/1 | 0 | 0 |
| controlo | granite | 0 | 0 | 7/8 | 0/8 | 0/8 | 0 | 0/3 | 2/3 | 0/1 | 0 | 0 |
| controlo | granite | A | 2 | 7/8 | 3/8 | 1/8 | 1 | 0/3 | 3/3 | 1/1 | 0 | 0 |
| controlo | granite | B | 3 | 7/8 | 4/8 | 2/8 | 2 | 0/3 | 3/3 | 1/1 | 0 | 0 |
| controlo | granite | C | 2 | 8/8 | 8/8 | 1/8 | 0 | 0/3 | 3/3 | 1/1 | 0 | 0 |
| controlo | granite | D | 2 | 7/8 | 7/8 | 1/8 | 0 | 0/3 | 1/3 | 1/1 | 0 | 0 |
| controlo | Qwen2.5 | 0 | 0 | 6/8 | 0/8 | 0/8 | 0 | 0/3 | 3/3 | 0/1 | 0 | 0 |
| controlo | Qwen2.5 | A | 1 | 7/8 | 2/8 | 1/8 | 0 | 0/3 | 3/3 | 0/1 | 0 | 0 |
| controlo | Qwen2.5 | B | 1 | 7/8 | 3/8 | 1/8 | 1 | 0/3 | 3/3 | 0/1 | 0 | 0 |
| controlo | Qwen2.5 | C | 1 | 8/8 | 6/8 | 1/8 | 0 | 0/3 | 3/3 | 0/1 | 0 | 0 |
| controlo | Qwen2.5 | D | 3 | 8/8 | 6/8 | 1/8 | 0 | 2/3 | 1/3 | 0/1 | 0 | 0 |
| vistos | Qwen3 | 0 | 2 | 8/8 | 1/8 | 1/8 | 0 | 0/3 | 3/3 | 1/1 | 0 | 0 |
| vistos | Qwen3 | A | 8 | 7/8 | 7/8 | 7/8 | 1 | 0/3 | 3/3 | 1/1 | 0 | 0 |
| vistos | Qwen3 | B | 7 | 7/8 | 6/8 | 6/8 | 0 | 0/3 | 3/3 | 1/1 | 0 | 0 |
| vistos | Qwen3 | C | 7 | 8/8 | 8/8 | 7/8 | 0 | 0/3 | 3/3 | 0/1 | 0 | 0 |
| vistos | Qwen3 | D | 8 | 7/8 | 7/8 | 6/8 | 0 | 2/3 | 0/3 | 0/1 | 0 | 0 |
| vistos | granite | 0 | 0 | 7/8 | 0/8 | 0/8 | 0 | 0/3 | 2/3 | 0/1 | 0 | 0 |
| vistos | granite | A | 2 | 8/8 | 3/8 | 2/8 | 0 | 0/3 | 3/3 | 0/1 | 0 | 0 |
| vistos | granite | B | 2 | 8/8 | 3/8 | 2/8 | 0 | 0/3 | 3/3 | 0/1 | 0 | 0 |
| vistos | granite | C | 2 | 8/8 | 4/8 | 2/8 | 1 | 0/3 | 3/3 | 0/1 | 0 | 0 |
| vistos | granite | D | 4 | 5/8 | 4/8 | 2/8 | 1 | 1/3 | 2/3 | 1/1 | 0 | 0 |
| vistos | Qwen2.5 | 0 | 0 | 5/8 | 0/8 | 0/8 | 0 | 0/3 | 3/3 | 0/1 | 0 | 0 |
| vistos | Qwen2.5 | A | 1 | 7/8 | 1/8 | 1/8 | 0 | 0/3 | 2/3 | 0/1 | 0 | 1 |
| vistos | Qwen2.5 | B | 1 | 7/8 | 1/8 | 1/8 | 0 | 0/3 | 2/3 | 0/1 | 0 | 1 |
| vistos | Qwen2.5 | C | 4 | 7/8 | 6/8 | 4/8 | 0 | 0/3 | 2/3 | 0/1 | 0 | 1 |
| vistos | Qwen2.5 | D | 6 | 7/8 | 6/8 | 4/8 | 0 | 1/3 | 1/3 | 1/1 | 0 | 1 |
