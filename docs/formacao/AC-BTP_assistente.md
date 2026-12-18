# Aurora como Assistente BTP (06/12/2026)

## Objetivo

Pôr a Aurora a fazer o trabalho do Assistente BTP da ConstruPilot.pt (`backend/engines/btp_assistant`: 11 ferramentas, regras PT-PT) **sem alterar a ConstruPilot**.
O modo ativa-se com `options.modo = "btp"` em `/v1/aurora/run`, sem anexos.

## Como funciona (`aurora_unified/btp_mode.py`)

- **Ferramentas e argumentos:** são escolhidos por regras determinísticas, com o mesmo contrato do `registry.py` da ConstruPilot. Um modelo de 4B escolhe ferramentas mal.
- **Dado crítico em falta:** a Aurora chama `pedir_precisao` e não assume valores (regra 3 do Assistente).
- **Confirmação:** `criar_orcamento`, `adicionar_item_orcamento` e `exportar_excel` levam `requires_user_confirmation = true`, como `NOMES_FERRAMENTAS_COM_CONFIRMACAO`.
- **Executado na Aurora:**
  - `abrir_app` (URL);
  - `calcular_escada`, com uma cópia do Stair Engine da ConstruPilot, validada com os testes dela (`ops/test_stair_engine_cp.py`, 15/15, sem desenhos nem PDF);
  - os totais de pré-visualização do orçamento (IVA 23 %).
- **Devolvido para a ConstruPilot executar:** preços, estimador, metrado, normas, biblioteca e gravação de orçamentos.
- **Texto das respostas de ferramenta:** usa modelos de frase fixos, por isso nenhum preço ou custo vem do modelo.
- **Conversa:** responde o modelo local, com as regras PT-PT do Assistente e alguns factos de referência (classes de betão Cx/y, A500NR, regra de Blondel, IVA normal 23 %).

## Medição (inferência real no PC, qwen3 4B)

| Exame | Antes | Depois |
|---|---|---|
| AC-BTP-01, desenvolvimento (20) | 2,5/20 = 12 % | **20/20 = 100 %** |
| AC-BTP-02, confirmação (12), escrito antes do treino e nunca usado para afinar | 1/12 = 8 % | **12/12 = 100 %** |
| AC-FILE-01, regressão (10) | 10/10 | 10/10 |

**Antes,** a Aurora inventava preços:
- «moradia nova 150 m² Braga» → valores por m² inventados;
- «casa 200 m² Faro premium» → «900.000 €»;
- «bloco PP 20» descrito como «polipropileno»;
- respondia em francês à pergunta em francês.

**Depois:**
- não há preços nas respostas de ferramenta;
- o B20, em francês, foi respondido em PT-PT;
- as escadas são calculadas pelo motor, com o aviso «não cabe» quando a projeção excede o espaço disponível.

**Testes próprios,** com frases que não são as dos exames (`ops/test_btp_mode.py`): revelaram 6 erros, corrigidos antes da medição:
- «Preciso de um orçamento…»;
- dígitos do `orc_…` lidos como quantidade;
- «m de comprimento»;
- «os tijolos»;
- «Sr.» com maiúscula;
- desnível lido no número errado.

## Limites

- **Formulações:** são cobertas por regras. Uma formulação muito diferente pode cair em «conversa», onde o modelo responde sem ferramenta.
- **Execução na ConstruPilot:** as ferramentas que dependem da ConstruPilot só ficam úteis quando a plataforma executar os pedidos. Ligar a Aurora ao Assistente BTP é uma alteração à ConstruPilot que não foi feita (decisão do utilizador).
- **Stair Engine** (código da ConstruPilot): o aviso de largura mínima 1,00 m aparece com a etiqueta «[REH]». O REH é o regulamento térmico, por isso a etiqueta deve ser revista na ConstruPilot.
- **Factos de referência:** foram escritos por mim. Os exames de conversa (B17–B19, H10) testam temas que estão nesses factos.

## Ronda 2: conversa com várias mensagens e frases difíceis (06/12/2026)

**O que mudou**
- `options.historico` (até 20 mensagens): quando a Aurora pede um dado (`pedir_precisao`, que guarda `para_ferramenta` e `argumentos_parciais`), a mensagem seguinte completa o pedido em curso. Exemplos: «tenho 5 m», «São 85 m², em Lisboa», «Cliente: Pedro Santos», «é o orc_…».
- **Mudança de assunto:** uma mensagem que não traz o dado pedido («O que é o betão C25/30?», «Obrigado») passa a conversa normal, sem repetir a pergunta nem guardar a frase como título.
- **Pedido novo:** um pedido novo («Afinal quero abrir o estimador») substitui o pedido em curso.
- **Histórico validado:** só papéis e argumentos conhecidos, com tipos numéricos verificados, porque vem do cliente.
- **Francês:** «ouvrir», «devis», «ajoute».
- **Escadas:** «vão de 4,2m».
- **Normas:** «Mostra-me a norma do RGEU…».
- **Contexto da conversa:** as últimas 4 mensagens entram como contexto nas respostas de conversa.

**Medição (inferência real no PC)**

| Exame | Antes | Depois |
|---|---|---|
| AC-BTP-03, desenvolvimento (16, incluindo 8 conversas de várias mensagens) | 6/16 = 38 % | **16/16 = 100 %** |
| AC-BTP-04, confirmação (10), escrito antes do treino | 5/10 = 50 % | **10/10 = 100 %** |
| Regressão AC-BTP-01 / AC-BTP-02 | 100 % / 100 % | 100 % / 100 % |
| Regressão AC-FILE-01 | 10/10 | 10/10 |

**Testes próprios:** `VariasMensagens`, `Frances` e `HistoricoMalicioso`, com frases que não estão nos exames. Revelaram que uma pergunta nova, feita enquanto um dado estava pendente, era guardada como título do orçamento. Isto foi corrigido antes da medição.

## Ronda 3: robustez e estratégia de aprendizagem rápida (06/12/2026)

**Exames**

| Exame | Antes | Depois |
|---|---|---|
| AC-BTP-05, desenvolvimento (erros de escrita, ES/EN, negações…) | 45 % | 100 % |
| AC-BTP-06, confirmação | 25 % | **79 %**: 3 falhas reais («orcamento p/», «stair calculator», «sobe… livres») |
| AC-BTP-07, nova confirmação, escrita antes de corrigir as famílias de falhas do 06 | — | **100 %** |
| AC-BTP-08, confirmação das medidas da escada, escrita antes de executar | — | **83 %**: falhou «que suba» |

Depois da correção do «suba», o AC-BTP-08 deixa de contar como confirmação.

**Regressão encontrada e corrigida:** H06 («desnível de 3,06 m, largura 0,90 m») passou a dar largura 3,06 com a atribuição das medidas por proximidade. Agora a atribuição segue a forma da frase: primeiro a pista colada a seguir ao número, depois a pista antes do número sem outro número pelo meio, por fim a pista à frente.

**Estratégia nova (pedido do utilizador: «andar mais rápido»)**
1. `btp_offline.py`: os 106 itens dos exames correm em 0,2 s fora do PC. O PC fica só para as respostas de conversa e para uma verificação no fim.
2. `btp_gen/gerador.py`: 3.000 frases de treino, 1.000 de validação e 1.500 de teste, com **modelos de frase de teste diferentes dos de treino** e ruído (sem acentos, erros de escrita, cumprimentos, «p/», PT/FR/ES/EN).
3. `btp_classifier.py` + `btp_gen/treinar.py`: classificador treinável (n-gramas de caracteres, inferência em Python puro).
   - Resultado honesto: 100 % no treino e só 87 % nos modelos de teste. Decora os modelos de frase.
   - Como reforço das regras (limiar escolhido na validação), **não melhorou o teste**. Ainda não está no router.
   - Fica pronto para quando houver conversas reais.

**Falhas que o gerador revelou em segundos** (corrigidas usando só treino e validação):
- nomes de clientes em minúsculas;
- erros de escrita em palavras de 5 letras («ecada», «escda»);
- cumprimentos antes de perguntas de explicação;
- plurais em inglês;
- «quanto custa o X» com materiais fora da lista.

Teste gerado (corrido uma vez, depois da correção): **96,7 % → 100 %** em 1.500 frases. Limite: o gerador e as regras foram escritos pela mesma pessoa, por isso estes números medem as famílias de erro conhecidas e não a linguagem real. O passo seguinte com mais valor são as conversas reais do Assistente BTP (`btp_assistant_conversations`), anonimizadas.
