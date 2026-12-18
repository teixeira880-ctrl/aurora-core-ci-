# Modelo comercial — estrutura (sem preços)

Os planos Free, Plus, Pro, Business, Enterprise e API ficam definidos como **limites configuráveis** sobre o que o Gateway já aplica por chave:
- pedidos por dia;
- tokens por dia e por mês;
- concorrência;
- modelos e motores permitidos.

| Dimensão | Mecanismo existente | Falta |
|---|---|---|
| Tokens, pedidos, concorrência | `keystore` + Guard (quota diária agora sem TOCTOU) | associar a conta ao plano |
| Modelos e motores por plano | F03 (`models`, `engines`) | scopes próprios para vídeo, 3D e imagem |
| Créditos multimédia | — | custo medido por tarefa (S7), débito antes da execução |
| Pagamentos e faturação | — | fornecedor de pagamentos (exige autorização e contrato do proprietário) |
| Aurora Finance | — | avaliar uma integração por API, sem partilhar dados nem afetar a sua certificação |

**Os preços não são definidos nesta ronda.** Sem o custo real por pedido e por tarefa medido na GPU (`INFRASTRUCTURE_PLAN.md`), qualquer preço seria inventado. As funcionalidades com custo elevado (vídeo) não devem ter uso ilimitado em nenhum plano.
