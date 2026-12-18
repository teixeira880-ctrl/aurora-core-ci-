# Plano de investimento de 50 000 € (Aurora + ConstruPilot)

**Estatuto.** Proposta. **Nenhuma compra nem contratação foi feita.** Os montantes são estimativas que derivam de [08](08-GPUS.md) e [07](07-MODELOS.md). O custo de pessoal interno não está incluído: assume-se que o desenvolvimento é feito pela equipa atual. Se for preciso contratar desenvolvimento externo, essa rubrica domina o orçamento e o plano tem de ser revisto.

## Princípio

**Medir antes de comprar.** O gargalo atual é de software (F01–F05, F12). Uma GPU cara antes das correções P0/P1 e do benchmark B3 seria capital imobilizado sem ganho de capacidade.

## Distribuição faseada

| Fase | Período | Rubrica | Montante | Gate de saída |
|---|---|---|---|---|
| **1. Correção e medição** | Meses 0–3 | Desenvolvimento P0/P1, com CI e ambiente de teste Linux (VPS) | 1 000 € | F01, F02 e F03 corrigidos com testes de regressão no CI |
| | | Benchmarks B3/B4 em GPU alugada à hora (H100/L40S, ≈ 300–600 h) | 1 500 € | Utilizadores simultâneos por GPU medidos; modelo escolhido por tarefa |
| | | API externa para B4 e protótipo do router | 500 € | Custo por tarefa medido |
| | | Validação ConstruPilot B1/B2 (engenheiro, revisão de 50 casos e 10 IFC) | 3 000 € | 0 erros com rótulo `deterministic`; erro ≤ 1 % por classe |
| | | Auditoria de segurança externa (pentest limitado ao Gateway e ao túnel) | 4 000 € | Sem achados críticos abertos |
| | | **Subtotal** | **10 000 €** | |
| **2. Produção inicial** | Meses 3–12 | Servidor GPU dedicado mensal (ex.: GEX130, 48 GB) × 9 meses | 7 600 € | Disponibilidade ≥ 99,5 % medida |
| | | Servidor CPU com Postgres e Redis gerido e backups (9 meses) | 2 700 € | RPO ≤ 24 h, restauro testado |
| | | API externa para tarefas difíceis (teto mensal configurado) | 2 700 € | Custo dentro do teto |
| | | Observabilidade, domínio, CDN/túnel, e-mail transacional | 1 000 € | — |
| | | Assessoria jurídica: RGPD, termos, DPA, licenças de modelos | 3 000 € | Documentação comercial aprovada |
| | | **Subtotal** | **17 000 €** | |
| **3. Reserva condicionada** | Meses 6–18 | Opção A: compra de estação com RTX PRO 6000 96 GB (≈ 18 000 €) **só se** B3 mostrar uma ocupação sustentada acima de 50–60 % e o TCO a 3 anos ficar abaixo do dedicado | até 18 000 € | Decisão documentada com dados de 3 meses de produção |
| | | Opção B: prolongar o dedicado e a API por mais 12 meses | ≈ 14 000 € | — |
| | | Contingência (câmbio, preços, imprevistos) | 5 000 € | — |
| | | **Subtotal** | **23 000 €** | |
| | | **Total** | **50 000 €** | |

## Porque não comprar já

1. O débito está limitado a uma inferência de cada vez (F05). Mais VRAM não muda isto.
2. Não há medições reais de procura nem de débito (todas N/V ou HIST).
3. Uma única estação é um ponto único de falha, sem redundância, para um produto comercial.
4. O dedicado mensal e a cloud à hora são reversíveis. A compra não é.

## Partilha Aurora / ConstruPilot

O ConstruPilot é o primeiro produto e o principal beneficiário: motor de medição, B1/B2 e validação. A infraestrutura é partilhada através da arquitetura multiempresa ([03](03-ARQUITETURA-FUTURA.md)). Uma chave de repartição razoável é o uso medido por produto, com base no ledger por organização × produto, em vez de percentagens fixas.
