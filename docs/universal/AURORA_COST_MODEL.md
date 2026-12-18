# Modelo de custos

Ainda não há custos medidos por tarefa. O que existe: o ledger do Gateway conta pedidos e tokens por chave (`usage.py`), agora também nas respostas das conversas.
Os preços propostos na missão (Free 0 €, Plus 4,99 €, Pro 14,99 €, Business 29,99 €) **não foram validados**. É preciso medir o custo por token e por segundo de GPU em infraestrutura real. Nenhuma cobrança está ativa.
Próximo passo: guardar o tempo de Core por resposta nos metadados da mensagem (já há `core_request_id`) e somar por chave.
