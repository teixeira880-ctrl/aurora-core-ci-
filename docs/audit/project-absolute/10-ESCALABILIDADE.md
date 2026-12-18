# Plano de escalabilidade: 5 000, 10 000 e 100 000 utilizadores

**Estatuto.** Modelo paramétrico. Todos os parâmetros são **pressupostos**, e os que mais pesam (débito por GPU e taxa de simultaneidade) têm de ser substituídos por medições (B3 e telemetria de produção). Nada aqui foi medido com inferência real.

## Registados vs simultâneos

```
U_reg   = utilizadores registados
DAU     = U_reg × a          (a = fração ativa por dia)
C_pico  = DAU × c            (c = fração em sessão simultânea na hora de pico)
R_inf   = C_pico × r         (r = pedidos de inferência por utilizador em sessão por minuto) / 60   [pedidos/s]
S       = R_inf × T          (T = duração média de um pedido de inferência em s) → streams simultâneos (lei de Little)
GPUs    = ⌈ S / k ⌉ + redundância   (k = streams simultâneos por GPU com p95 aceitável: MEDIR em B3)
```

Pressupostos ilustrativos (B2B, horário laboral): a = 0,25; c = 0,10; r = 1; T = 6 s; k = 16 para um modelo de 4–8B em GPU de 48 GB com batching. **k é desconhecido** e é o parâmetro mais sensível.

| | 5 000 | 10 000 | 100 000 |
|---|---|---|---|
| DAU (a = 0,25) | 1 250 | 2 500 | 25 000 |
| Simultâneos no pico (c = 0,10) | 125 | 250 | 2 500 |
| Pedidos de inferência/s (r = 1/min) | 2,1 | 4,2 | 41,7 |
| Streams simultâneos (T = 6 s) | 12,5 | 25 | 250 |
| GPUs (k = 16) + N+1 | 1 + 1 | 2 + 1 | 16 + 2 |
| **Hoje** (k efetivo = 1, `Semaphore(1)`) | 13 "GPUs" ou fila | 25 | 250: **inviável** |

Sensibilidade: com k = 4, os valores passam a 4/7/63 GPUs; com k = 32, a 1/1/8. Por isso, B3 vem antes de qualquer compra.

**O cálculo determinístico** (p50 de 12 ms com 4 pedidos simultâneos, EXEC; o débito de sucesso medido foi limitado pela lane partilhada, com 19 de 32 pedidos a receberem 503) não é o gargalo, desde que tenha uma lane própria (F04).

## O que muda por patamar

| Patamar | Arquitetura | Infraestrutura indicativa | Custo mensal indicativo (estimativa) |
|---|---|---|---|
| **Hoje → 5 000** | P0/P1 corrigidos; lanes separadas; servidor de inferência com batching; Postgres/Redis; 2 réplicas do Gateway | 1 GPU dedicada de 48 GB + 1 de reserva (ou cloud à hora como reserva) + 1–2 servidores CPU | 1 200–2 500 € (dedicado + CPU + API com teto) |
| **10 000** | Multiempresa completo; filas assíncronas; workers de documentos horizontais; CDN | 2–3 GPUs + cluster CPU pequeno; armazenamento de objetos | 2 500–5 000 € |
| **100 000** | Multirregião ou multi-AZ; autoscaling de inferência; Postgres com réplicas; fila distribuída; SRE de prevenção; SOC 2 / ISO 27001 em preparação | 10–20+ GPUs (dependendo de k) ou mistura reserva/cloud; Kubernetes ou equivalente | 20 000–60 000 € (muito dependente de k e do mix com a API) |


## Custos anuais e TCO a 3 anos por patamar (estimativas)

Os valores derivam do custo mensal indicativo acima (× 12 e × 36). Excluem pessoal, IVA e impostos, e não incluem crescimento ao longo dos 3 anos.

| Patamar | Mensal | Anual | TCO 3 anos |
|---|---|---|---|
| 5 000 | 1 200–2 500 € | 14 400–30 000 € | 43 200–90 000 € |
| 10 000 | 2 500–5 000 € | 30 000–60 000 € | 90 000–180 000 € |
| 100 000 | 20 000–60 000 € | 240 000–720 000 € | 0,72–2,16 M€ |

A amplitude reflete sobretudo o k desconhecido e a fração de pedidos enviados para a API. Ambos passam a valores medidos após B3/B4 e 3 meses de produção.

## Componentes que impedem escalar hoje (por ordem)

1. `Semaphore(1)`, `MAX_ACTIVE=1` e o `LOCK` do worker (F05): débito de 1.
2. Estado em ficheiro e em memória (F12): impede mais de um processo do Gateway.
3. Contador de falhas global (F01): com mais clientes, mais falsos bloqueios.
4. Sem organização/produto (F21): não dá para faturar nem isolar.
5. Sem observabilidade por organização e produto: não dá para medir c, r e T.
