# Caminho para modelos próprios da Aurora

Estado: **PLANO.** Nenhum modelo próprio foi treinado. Nada aqui é uma capacidade.

## O que já existe e serve de base

| Peça | Estado | Para quê |
|---|---|---|
| Benchmark independente (`ops/bench/general`) | Datasets fixados por sha, licenças verificadas, Wilson e McNemar, held-out disjunto | Medir cada modelo candidato contra o atual, no mesmo protocolo |
| Model Router medido (`router.py` + `build_route_table.py`) | Regra pré-registada | Um modelo próprio só entra numa rota se ganhar com significância nos dados de calibração |
| Faixa exata (`exactlane.py` + `exactmath.py`) | Implementada; ativação condicionada à medição | Parte do raciocínio fica fora dos pesos: o modelo formula, a Aurora calcula |
| Motores determinísticos (engenharia) | Em produção no ramo base | Mesma ideia, no domínio da construção |
| Avaliação de STT (`ops/bench/speech`) | WER pt-BR medida | Mesmo método para voz |

## Etapas e condições

| Etapa | O quê | Pré-condições | Critério de aceitação |
|---|---|---|---|
| 1. Afinar | LoRA sobre um modelo base com licença Apache-2.0 já verificada (Qwen3-4B, Granite 3.3 2B), com dados públicos de licença comercial verificada | GPU autorizada pelo proprietário; dados escolhidos e auditados; **sem dados privados de utilizadores** | Ganho com McNemar p < 0,05 no held-out face ao modelo base, sem regressão significativa noutras categorias |
| 2. Destilar | Modelo pequeno treinado com respostas de um maior, em tarefas onde o maior ganha | Licença do modelo professor permite usar as saídas para treino (verificar caso a caso) | Igual à etapa 1; latência medida em CPU no Acer |
| 3. pt-PT | Conjunto de avaliação e treino em português europeu | Conjunto com licença verificada. Hoje não existe; o Common Voice exige conta, que é uma ação externa | WER/accuracy medidas em pt-PT, não pt-BR |
| 4. Pré-treino próprio | Modelo de raiz | Orçamento e infraestrutura que hoje não existem | Fora de alcance; só depois das etapas 1 a 3 |

## Regras

- **Dados de conversas:** nunca entram em treino sem autorização explícita do proprietário e base legal (RGPD). A memória pessoal e o histórico são por dono e não alimentam aprendizagem global.
- **Claims:** nenhum anúncio de superioridade sem a comparação emparelhada no mesmo protocolo e no held-out.
- **Licenças:** cada modelo base, dataset e modelo professor é registado em `AURORA_LICENSE_AUDIT.md`, separando a etiqueta do cartão do texto lido.
