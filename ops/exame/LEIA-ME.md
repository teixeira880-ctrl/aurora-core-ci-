# Exame congelado de construção PT/FR (fase 0)

- `gerar_exame.py` — 5 tipos (cálculo, texto curto, JSON, documento longo, planta e tabela), metade PT, metade FR; respostas calculadas por regra.
- `corrigir.py` — correção por regra (número com tolerância de 1 %, letra, texto exato, JSON campo a campo); `python3 corrigir.py` corre os testes.
- `correr_exame.py dev|reservado <modelos>` — mesmas perguntas para todos os modelos (Ollama, temperatura 0), McNemar exato entre pares.
- `teste_isolamento.py` — falha se o código de treino/router referir a parte reservada ou se uma pergunta reservada aparecer nos dados de treino; corre no ciclo noturno antes do treino.
- `dev_v2.jsonl` — conjunto de desenvolvimento (semente pública `dev-v2`, 200 perguntas): pode ser visto e usado para afinar.
- O conjunto reservado (300 perguntas) é gerado **só no servidor** com uma semente aleatória que não é guardada; existe apenas cifrado em `/var/lib/aurora/exame/reservado/`, com o SHA-256 no `MANIFEST.json`. Nunca entra no git, no treino nem no router; só se usa na decisão final de cada fase.

Regra de decisão (fixada antes do primeiro ensaio): taxa de acerto global no reservado, McNemar bilateral, α = 0,05, diferença mínima +10 pontos.

Versões: v1 (13/12/2026) retirada antes de qualquer uso do reservado — chave JSON «artigo» ambígua (item ou número), classe de betão sem «C» recusada, respostas arredondadas a 2 casas. v2 em vigor.

## v3 (13/12/2026)
A v2 ficou com efeito de teto no conjunto de desenvolvimento: 30B 197/200, modelo principal 198/200, DeepSeek 14/14 nas primeiras, aurora-4b 166/200.
Com o 30B a 98,5 %, «+10 pontos sobre o 30B» era impossível. A v2 foi retirada sem o reservado ter sido usado.
A v3 só tem perguntas de vários passos: ELU com duas ações variáveis, vigas contínuas, cargas pontuais fora do meio vão, flechas, armaduras → número de varões,
quantidades com vãos e quebras, escadas, perdas térmicas, valas; memórias descritivas com revisões; adendas que anulam e corrigem artigos (JSON);
cadernos de encargos de 60–90 artigos com remissões em cadeia, elementos definidos por referência e aditamentos; plantas com vãos, rodapés e preços.

## v4 (13/12/2026)
Na v3 o modelo principal qwen4 (56B aberto, Apache 2.0) fez 197/200, o 30B 142/200, a aurora-4b 88/200.
Regra aprovada por Martinho Araujo: a Aurora Pro só é nossa se bate o seu próprio modelo de origem (+10 pontos, McNemar) e não fica abaixo do melhor modelo aberto em produção.
Para medir isso com margem, a v4 é o nível 3: coeficientes das normas que não vêm no enunciado (ψ do EN 1990, quadros 3.1 e 4.4N do EC2, Rsi/Rse da EN ISO 6946),
dimensionamento com o diagrama retangular, mapas de armaduras, aditamentos datados fora de ordem, cadeias de 4 remissões em cadernos de 140–200 artigos,
plantas com vãos noutra tabela e preços numa terceira. Valores pequenos pedem 3 algarismos significativos. num_predict sobe para 16384 (modelos que pensam).

## Regra «a aurora-4b é nossa» (aprovada por Martinho Araujo, 17/12/2026 21:14)
A regra de 13/12 (bater a origem por +10 e não ficar abaixo do melhor modelo aberto em produção) aplica-se à Aurora Pro.
Para a aurora-4b vale esta, por ser um modelo de 4B que não pode igualar a qwen4:
1. bate a sua origem, Qwen3-4B base (qwen3:4b-instruct-2507), por ≥ 10 pontos no exame reservado, McNemar bilateral α = 0,05;
2. está em produção (Ollama e vLLM) com a regressão do gateway 24/24;
3. foi treinada só com dados próprios (motores, factos validados, conversas próprias), nunca com respostas de Gemini/OpenAI/Anthropic;
4. mostra o que aprendeu numa sessão nova.
Afirmação permitida se passar: «modelo próprio, afinado por nós com os nossos dados sobre a base aberta Qwen3-4B (Apache 2.0)» — nunca «criado de raiz».
O reservado corre uma única vez, com as duas chaves (Martinho e Ângelo), quando o dev mostrar ≥ +15 pontos.

### Linha de base aurora-4b vs origem (17/12/2026, no vLLM — o Ollama foi reiniciado por terceiros a meio da primeira tentativa)
| Teste | Qwen3-4B base (origem) | aurora-4b (produção) |
|---|---|---|
| Pedidos aos motores (motor + parâmetros) | 83/120 | 119/120 |
| Factos treinados | 15/68 (22 %) | 36/68 (53 %) |
| Factos de controlo (não treinados) | 5/13 | 4/13 |
| Exame dev v4 (200) | a correr | a correr (histórico: 48/200) |
