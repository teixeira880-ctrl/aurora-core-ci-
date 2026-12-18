# Custos de infraestrutura

## Estado: **NÃO MEDIDO**
Nenhum custo foi medido nesta fase e nenhuma despesa foi feita. Não há fatura nem preço por hora verificado neste repositório; o custo por pedido depende das medições da fase G.

## Componentes de custo
| Componente | O que se sabe | Falta |
|---|---|---|
| GPU de produção (Scaleway H100) | existe e está em uso; `aurora-autooff` e o porteiro desligam-na por inatividade | preço por hora contratado e horas reais por mês (faturas do proprietário) |
| GPU de recurso (RunPod, pelo porteiro) | código em `deploy/porteiro` | preço e uso |
| Synthesia · Autodesk APS | serviços pagos externos | contratos e consumo |
| Armazenamento e cópias | sem política de cópias testada | volume e destino |
| Pesquisa web | SearXNG próprio (sem custo por pedido); DuckDuckGo sem contrato | decisão 4/5 |

## Como calcular o custo por pedido (quando houver medições)
`custo_pedido ≈ preço_hora_GPU × segundos_GPU_do_pedido / 3600 / utilização_média`

- Os `segundos_GPU_do_pedido` vêm da fase G.
- Proposta S7 (não implementada): o ledger regista os segundos GPU por chave e por motor. Depois, cada plano pode ter um teto em segundos GPU por mês, em vez de um valor em euros inventado.

## Escala horizontal
Antes de juntar uma segunda GPU ou um segundo processo do Gateway, as quotas, os pedidos em curso e os limites da pesquisa web têm de passar para armazenamento partilhado (achado F1-P1 em `SECURITY_AUDIT.md`).
