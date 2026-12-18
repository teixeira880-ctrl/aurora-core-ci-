# Fase 0 — bases antes da fase 1

Critérios: ver a tabela «Definição de feito da fase 0» no documento Estratégia Aurora.

| Peça | Ficheiro | Estado |
|---|---|---|
| Exame congelado (240 reservadas + 60 de desenvolvimento, 5 tipos, correção por regra) | `exame.py` | código e testes prontos; falta **criar a versão 1.0** com as chaves dos dois fundadores |
| Parte reservada cifrada, SHA-256 no manifesto, abertura só «decisao-final» e registada | `exame.py` | pronto |
| Isolamento: treino, destilação, cérebro, gateway e Core não leem o exame | `test_exame.py` | teste automático |
| Estatística: McNemar exato, Holm, tamanho de amostra, regra de falha (+10 pontos, p < 0,05) | `estatistica.py` | pronto |
| Registo de cada pedido (motor, tamanhos, tempo, custo estimado, fim, verificação, cascata) | `aurora_unified/config.py` `registar_pedido` | código pronto; instalar na GPU depois da ronda |
| Painel do registo (p50/p95, custo, cascata, erros) | `painel.py` | pronto |
| Política de dados (RGPD) | — | por escrever e aprovar |
| Medições de operação (arranque a frio, comutação para a cascata, alerta de orçamento) | — | depois do registo instalado |

Criar a versão 1.0 (numa máquina dos fundadores; as chaves nunca entram no repositório):

    python3 ops/fase0/exame.py criar --saida exame_v1 --chave-saida <pasta do Martinho>/aurora_exame.key --chave-saida <pasta do Ângelo>/aurora_exame.key
