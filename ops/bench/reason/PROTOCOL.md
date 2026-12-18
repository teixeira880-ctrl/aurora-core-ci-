# Aurora Reasoning Engine — protocolo reason-v1 (pré-registado)

Estado: **congelado** (conjuntos, oráculos, avaliador, runner e protocolo; hashes em `FROZEN_sha256.txt`). Nenhuma execução real antes deste commit. Os conjuntos e este protocolo são congelados num commit, com hashes, antes de existir código do motor e antes de qualquer execução.

## Hipótese (escrita antes dos dados)
Com o modelo local de 4B, o efeito mais provável do motor é transformar respostas erradas em abstenções fundamentadas, não aumentar o número de respostas certas. A hipótese principal mede exatamente isso.

## Conjuntos
| Conjunto | Quem escreve | Uso |
|---|---|---|
| `calib_v1.jsonl` | Executor | Desenvolvimento e afinação. Inclui problemas inspirados nas falhas conhecidas, só para diagnóstico |
| `heldout_v1.jsonl` | Subagente novo, que recebe só a especificação de domínios e formatos (`HELDOUT_SPEC.md`) e um programa-solução por item | Avaliação final, corrida uma vez por faixa |
| `public_v1.json` | Seleção por semente de itens gsm8k e mbpp sem sobreposição com `sample_calib`, `sample_heldout` e `sample_n20` | Fatia pública |

- **Domínios:** matemática, engenharia, finanças, lógica, programação, interpretação.
- **Estruturas:** cada item tem uma etiqueta `structure`, com no máximo **2 itens por estrutura** em cada conjunto. A análise das falhas é feita ao nível da estrutura.
- **Itens sem resposta:** em cada domínio quantitativo, 1 em cada 6 itens não tem dados suficientes. A resposta correta é `SEM_DADOS`. Os resultados são reportados com e sem estes itens.
- **Oráculos:** cada item traz um programa-solução em Python com `Fraction`. O executor corre os programas para obter os oráculos (`make_oracles.py`); no held-out fá-lo sem ler os itens.

## Formato de resposta (igual em todos os braços)
- Todos os prompts terminam com a instrução de acabar com uma linha `RESPOSTA: <valor>`.
- Só a **última** linha `RESPOSTA:` é avaliada. Sem essa linha, o item conta como errado.
- Abstenção: `RESPOSTA: SEM_DADOS`.
- **Numérico:** correto se `|x − o| ≤ max(0,006; 1e-5·|o|)`. Uma unidade depois do número é ignorada, porque a pergunta fixa a unidade. O número pode vir em formato pt-PT ou com ponto decimal; um ponto só é separador de milhar se o valor tiver dois ou mais grupos ou vírgula decimal.
- **Escolha** (lógica): a letra, comparada exatamente.
- **Código:** a última função num bloco de código, corrida contra os testes do item na sandbox do avaliador.
- Antes do held-out, todas as saídas da calibração são verificadas à mão contra o avaliador; cada divergência é registada.

## Resultado por item
Cada item tem um de três resultados: **correto**, **abstenção** ou **errado**. Uma abstenção num item sem resposta conta como correta.

## Braços
1. **plain:** o modelo sozinho.
2. **agent:** o agente atual (agent-v1.2), congelado.
3. **engine:** o modelo com o Reasoning Engine.
4. **engine+motores:** igual ao 3, mais os motores determinísticos de construção. Quando nenhum motor se aplica ao item, o braço 4 reutiliza o registo do braço 3, e isso é dito no relatório.

O mesmo modelo e o mesmo runtime em todos os braços: aurora-pro, ou seja, Qwen3-4B Q4_K_M via o adaptador de desenvolvimento em CPU, com temperatura 0 e seed 0.

O encaminhamento, o recurso a outro braço e a verificação são **políticas sobre os registos gravados de cada braço**. São fixadas na calibração e avaliadas offline no held-out, como em `build_route_table.py`.

## Critério de aceitação (único teste primário, agregado)
O motor (a política final fixada na calibração) é comparado com o **plain** no held-out quantitativo (matemática, engenharia, finanças, interpretação e fatia gsm8k). É aceite só se cumprir as duas condições:
1. **Menos respostas erradas entregues:** McNemar exato emparelhado sobre o indicador "errado", com p < 0,05 a favor do motor.
2. **Margem de corretas:** corretas(motor) ≥ corretas(plain) − ⌈0,05·n⌉.

Tudo o resto é descritivo: as comparações com o agente e entre os braços 3 e 4, a latência, a memória, os tokens e os resultados por domínio. As faixas de lógica e de programação só têm held-out depois de a faixa ser congelada; até lá, os seus held-outs não são corridos.

**Mesmo que seja aceite, nada é ativado sem decisão do proprietário.**

## Potência (detetável)
O n é calculado a partir dos segundos por chamada medidos (plain ≈ 45 s, agente ≈ 15 s, motor estimado ≈ 100 s): held-out quantitativo n ≈ 64. Com p < 0,05 no McNemar exato, a regra exige, por exemplo, 8–0, 10–1 ou 12–2 pares discordantes a favor do motor. Um efeito de 3 ou 4 itens líquidos não é detetável e será reportado como nulo.

## Métricas
- Exatidão, abstenção e erro por braço e por domínio, com intervalos de Wilson.
- Latência: mediana e p90.
- Tokens: prompt e completion.
- Memória: RSS máximo do adaptador e do processo do braço, lido de `/proc`.
- Custo computacional: segundos de CPU por item.
- **Alucinação:** contagem operacional por item (definida abaixo).
- **Erros de formulação:** rubrica fixa (`FORMULATION_RUBRIC.md`) aplicada à mão às respostas erradas, antes de olhar para o braço do motor.

## Alucinação (definição operacional)
Conta-se uma alucinação quando se verifica qualquer uma destas condições:
- responde com um valor a um item sem resposta;
- usa, num programa ou formulação, uma constante numérica que não está na pergunta nem na lista de constantes permitidas (unidades, 100 para percentagens, 0, 1, 2);
- dá uma resposta final diferente do resultado da ferramenta que ele próprio chamou.

## Afinação
- Só na calibração, com no máximo **3** iterações do motor.
- Cada iteração é registada com o seu diff e o resultado.
- Depois, o motor, o avaliador e as políticas são congelados com hashes, e o held-out corre uma única vez.

## Autoria do held-out
O `heldout_v1.jsonl` foi escrito por um subagente novo, que recebeu só o `HELDOUT_SPEC.md` e não leu mais nenhum ficheiro do repositório. Os scripts que usou estão em `authoring/`. O executor gerou os oráculos com `make_oracles.py`, que só imprime contagens: 72 itens, 12 por domínio, 8 sem resposta, todas as estruturas distintas e 88/88 testes de código a passar contra `ref`. O executor não leu os itens. **Os scripts em `authoring/` contêm os itens; ninguém do lado do executor os lê antes do held-out.**

## Emenda v1.1 (2026-12-09, antes de qualquer chamada de calibração)
Resulta da revisão do protocolo pela ferramenta Advisor. A identidade do revisor não está confirmada, por isso o estado é REVIEW_PENDING. Os hashes da versão v1 continuam no histórico git (commit d3fb8d0). Os da v1.1 estão em `FROZEN_sha256.txt`.

**A1. Congelamento em duas fases.**
- Fase 1 é este commit.
- A fase 2 acontece antes do held-out e acrescenta os módulos do motor e a nova versão de `run.py`, com os braços `engine` e `engine_tools`.
- Entre as duas fases, os caminhos `plain` e `agent`, o `prompt()` e o `SUFFIX` de `run.py` têm de ficar iguais byte a byte. O diff entre fases é commitado como evidência.
- `score.py` e `aurora_unified/agent.py` não mudam na fase 2.

**A2. Alterações ao avaliador.**
- Só são permitidas durante a calibração.
- Aplicam-se a todos os braços, com nova pontuação completa, e ficam registadas.
- Depois da primeira chamada de held-out não há alterações. Qualquer defeito é reportado junto do resultado.

**A3. Guarda das faixas.** `run.py --split heldout` sem `--domains` corre só as quatro faixas quantitativas. Se pedir `logic` ou `programming`, recusa, a menos que se passe `--allow-frozen-lane`. Essa opção só é usada depois de a faixa correspondente estar congelada.

**A4. Resposta ausente ou truncada.**
- Uma resposta sem linha `RESPOSTA:` legível conta como **errada** no teste primário. Isto inclui o corte por `max_tokens`.
- É também contada à parte, como `sem_linha`, por braço.
- Esta regra é igual para todos os braços.

**A5. Mecânica do teste primário.**
- Indicador por item: errado (`wrong`) versus não errado (`correct` ou `abstained`).
- Teste: McNemar exato (binomial sobre os pares discordantes), **unilateral** a favor do motor, com α = 0,05.
- A margem de corretas é o **número emparelhado** de itens em que o plain acerta e o motor não. Tem de ser ≤ ⌈0,05·n⌉. Não se usa a diferença líquida.

**A6. Resultado inconclusivo.**
- Se houver menos de 6 pares discordantes no total, o resultado é **inconclusivo e nada é ativado**.
- Qualquer alteração de n acontece antes do held-out, por nova emenda.

**A7. Definições operacionais.**
- **Iteração:** uma corrida completa do motor sobre a calibração, depois de uma alteração de código ou de prompt.
- **Uma passagem:** é permitido retomar uma corrida interrompida.
  - Só se repetem as chamadas com erro de transporte.
  - Os itens com registo nunca são repetidos.

**A8. Igualdade dos braços.**
- O braço `agent` recebe o mesmo `prompt(item)` que o `plain`, incluindo a instrução de SEM_DADOS, e pode portanto abster-se.
- Cada registo guarda:
  - `runtime`: sha256 do GGUF e do adaptador, temperatura e seed;
  - o RSS máximo do processo do runner.

**A9. Tolerância perto de zero.** Os oráculos numéricos com |valor| < 1 são 1 de 20 na calibração e 2 de 40 no held-out. São só contagens. Nestes itens, a tolerância absoluta de 0,006 é larga. São sinalizados no relatório e aparecem também com tolerância relativa de 1e-3.

**A10. Rubrica.**
- A codificação dos erros de formulação é feita por um subagente novo, com os rótulos dos braços removidos.
- Se não for possível, é rotulada como não cega e apenas descritiva.

## Registo de alterações ao avaliador durante a calibração (A2)
- **Correção 1 (2026-12-09, depois do plain na calibração e antes de qualquer braço do motor):** nos itens de código, quando não há bloco cercado, o avaliador passa a ler o código a partir do último `def <nome>` até ao fim da resposta.
  - **Motivo:** na calibração, o plain respondeu às 6 perguntas de código com `RESPOSTA: def ...` sem cerca, e foi avaliado como "sem bloco".
  - **Âmbito:** aplica-se a todos os braços, com nova pontuação feita pelo `report.py --regrade-code`.
  - **Itens numéricos e de escolha:** não mudam.
  - **Teste primário:** não é afetado, porque as faixas de código estão fora do teste primário.

## Constatação na calibração: o braço do agente e o sufixo `RESPOSTA:` (2026-12-09)
**O que acontece:** o `prompt(item)` pede que a resposta termine com `RESPOSTA: …` (A8). Isso entra em conflito com o formato JSON do agente. Muitas vezes o modelo escreve `RESPOSTA: 15/4` em texto e o agente termina em `fallback` com a resposta vazia.

**Regras mantidas:**
- A regra pré-registada continua em vigor: um estado não respondido conta como errado, como no agent-v1.2.
- O braço não muda, por causa de A1.

**Leitura adicional:** o relatório acrescenta uma variante **descritiva**, `agent_product`, em que um estado não respondido passa para o registo do plain, como o produto faria. As duas leituras são reportadas, e nenhuma delas entra no teste primário.

## Emenda v1.2 (2026-12-09, na calibração, antes de qualquer chamada de held-out ou da fatia pública)
Segue a 2.ª revisão do Advisor. O estado continua REVIEW_PENDING.

**B1. Prompt do agente.**
- O braço `agent` recebe `agent_prompt(item)`: o enunciado mais a instrução de SEM_DADOS, sem exigir a linha `RESPOSTA:`, que choca com o protocolo JSON do agente.
- O runner embrulha a resposta do agente em `RESPOSTA:`.
- A calibração do agente é repetida com este prompt. A corrida v1.1 fica arquivada como evidência.
- Isto substitui A8 só para este braço. O caminho `plain` fica igual byte a byte.

**B2. Sonda gsm8k.** O probe são 8 itens gsm8k da `sample_calib` do benchmark geral, escolhidos com a seed 20261212 (`probe_v1.json`).
- Corre com `plain` e com `engine` na iteração 2, mais o vocabulário inglês no verificador.
- O verificador é testado de novo sobre as formulações gravadas da iteração 2: 0 decisões mudam na calibração.
- O probe nunca entra no teste primário.

**B3. Braço e política do teste primário (escolhidos na calibração).**
- Braço `engine`, política **`tiered_plain`**:
  - o motor passa todas as verificações → entrega o valor do motor;
  - falha só verificações moles (`units`, `asked`) → entrega o valor do motor se concordar com o plain (tolerância do avaliador), senão abstém-se;
  - o modelo abstém-se depois da contestação → abstém-se;
  - qualquer outro caso (falha dura, sem formulação) → entrega a resposta do plain.
- **Porquê:** nos 24 itens quantitativos da calibração, a projeção para n = 64:
  - `tiered_abstain` perde 3 de 24 corretas (12,5 %), cerca de 8 a n = 64, acima da margem de 4;
  - `tiered_plain` perde 0 e tem 4–0 pares a favor.
- O braço `engine_tools` fica descritivo: tem mais perdas, e na calibração houve um motor de vigas chamado num item de finanças.
- `report.py --policy` passa a ser obrigatório.

**B4. Âmbito do teste primário.** `report.py --split heldout,public --primary` junta os itens numéricos das 4 faixas quantitativas do held-out com a fatia gsm8k pública.

**B5. Guarda da fatia pública.** `--split public` sem `--domains` corre só faixas quantitativas. Os 8 itens mbpp (faixa de programação) ficam por correr até a faixa estar congelada.

**B6. Iteração 3 (a última).**
- É lançada só depois da sonda.
- **Regra para a manter**, fixada antes de a correr: a iteração 3 só substitui a 2 se, com `tiered_plain` nos 24 itens quantitativos da calibração mais os 8 do probe, tiver:
  - um número de respostas erradas entregues igual ou inferior ao da iteração 2;
  - uma perda emparelhada igual ou inferior à da iteração 2.
- Caso contrário, fica congelada a iteração 2.

**B7. Fase 2 do congelamento.**
- Congela `score.py` com a correção 1 (A2): as alterações ao avaliador eram permitidas na calibração, e o que A1 proíbe é mudá-lo depois da fase 2.
- Os hashes cobrem também `reasoning/*`, `report.py`, `exactmath.py`, `cp_engines/beam.py`, `cp_engines/medicoes.py`, `probe_v1.json` e `public_v1.json`.
- O diff de `run.py` desde a fase 1 (0fecfac) é guardado como evidência.

**B8. Custo da política.** `tiered_plain` usa as chamadas do plain e as do motor. A latência, o CPU e os tokens do braço reportado são a soma dos dois.

**B3′ (substitui a escolha de política em B3, antes da iteração 3).** A sonda gsm8k mostrou que uma formulação que passa todas as verificações também pode estar errada: 2 de 8 itens, em que o plain acertou. Por isso a política do teste primário passa a ser **`tiered_verify`**:
- qualquer valor do motor que passe as verificações, ou que falhe só as moles, é entregue apenas se concordar com a resposta independente do plain;
- se discordar → abstém-se;
- se o modelo se abstiver → abstém-se;
- se não houver valor ou houver falha dura → resposta do plain.

Resultado nos 32 itens (24 da calibração e 8 do probe, iteração 2):

| Política | Erradas | Pares a favor/contra o motor | Perda emparelhada |
|---|---|---|---|
| plain | 6 | — | — |
| `tiered_verify` | 2 | 4–0 | 2 (6,25 %, cerca de 4 a n = 64) |
| `tiered_plain` | 4 | 4–2 | 2 |

**Ressalva:** este é o caso mais justo face à margem. A regra B6 aplica-se com `tiered_verify`, sobre estes 32 itens.

**Alteração da iteração 3 ao verificador:** uma palavra de unidade alfabética desconhecida (por exemplo "employees", "emails") passa a ser uma contagem adimensional, e não uma falha. Na calibração e no probe, estas falhas eram rótulos de contagem e não erros.

## Decisão da iteração 3 (regra B6) e congelamento da fase 2
Resultados com `tiered_verify`, sobre os 24 itens quantitativos da calibração e os 8 do probe:

| Iteração | Erradas | Perda emparelhada | Pares a favor/contra o motor |
|---|---|---|---|
| 2 | 2 | 2 | 4–0 |
| 3 | 2 | 4 | 4–0 |

A iteração 3 **não cumpre** a regra, porque a perda emparelhada aumenta. **Fica congelada a iteração 2**: o código do motor é o mesmo com que correu o probe, incluindo o vocabulário inglês.

O parsing inglês de milhares ("1,200" = 1200) foi escrito mas não chegou a entrar no código: a substituição falhou sem erro. Fica **inativo** e é declarado aqui. "1,200" é lido como 1,2 e como 1,200 em pt-PT.

Calibração do agente com o prompt B1:

| Leitura | Corretas | Erradas | Sem linha |
|---|---|---|---|
| Prompt B1 | 16/36 | 20 | 5 |
| Com o sufixo anterior (v1.1) | 8/36 | — | 21 |

O braço do agente é descritivo.

Os hashes da fase 2 estão em `FROZEN_stage2_sha256.txt`. O diff de `run.py` desde a fase 1 está em `stage2_run_py.diff`.

## Resultado do held-out (2026-12-09)
**REJEITADO.** O teste foi feito com o braço `engine` e a política `tiered_verify`, sobre n = 64 itens.

- **Erradas:** 5 contra 11. Os pares discordantes ficam 6–0, com p = 0,0156; a condição 1 é cumprida.
- **Corretas perdidas** (contagem emparelhada): 9, acima da margem de 4; a condição 2 falha.

Nada é ativado. Detalhes em `docs/universal/evidence/reason/heldout/README.md`.
