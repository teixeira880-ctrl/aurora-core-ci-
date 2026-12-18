# Separação de cargas de trabalho — Etapa B

Objetivo do pedido (§7): separar as cargas com a arquitetura mais simples que dê isolamento, sem microserviços desnecessários. Requisitos:
- um chat lento não bloqueia cálculos;
- análise documental pesada não bloqueia endpoints administrativos;
- uma falha da GPU não para cálculos só de CPU.

## 1. Mapa das cargas

| Carga | Recurso real | Onde corre | Admissão (gateway → Core/worker) | Isolada de |
|---|---|---|---|---|
| Matemática determinística (`concrete_volume`) | CPU, microssegundos | Core, no loop | `lane.calc` → classe `compute` | Inferência, worker, tarefas de modelo |
| Motores geométricos (IFC/DWG, inventário) | CPU, processo filho (.NET) | Worker, classe `cpu` (`plans.inspect`) | `lane.worker` → lock `cpu` | Visão, inferência, cálculo |
| Inferência LLM (chat, passos do orquestrador) | GPU / servidor de modelos | Ollama local, via Core | `lane.heavy` → classe `inference` (1) | Cálculo, worker CPU |
| Inferência multimodal (visão) | GPU / servidor de modelos | Worker, classe `gpu` (processo filho) | `lane.worker_gpu` + **lease de inferência** no Core → lock `gpu` | PDF/OCR/tabela, cálculo. **Partilha** a GPU com o chat, de propósito |
| PDF | CPU, processo filho | Worker `cpu` (`pdf.read`, `pdf.search`) | `lane.worker` | Visão, inferência, cálculo |
| OCR | CPU (Tesseract), processo filho | Worker `cpu` (`ocr.read`) | `lane.worker` | Visão, inferência, cálculo |
| Embeddings | GPU / servidor de modelos | Core `run_embedding` | `lane.heavy` → classe `inference` | Cálculo, worker |
| Pesquisa de conhecimento | CPU (lexical) / externo (v82–v87) | Worker `memory` (em processo); routers do Core (threadpool) | `lane.worker` / classe `inference` (lista conservadora) | Cálculo |
| Tarefas administrativas | CPU, leve | Core `/admin/api/*` (fora do Guardian) | Nenhuma fila | Tudo o que usa filas |
| Tarefas assíncronas (`/v1/tasks`) | — | Gateway | Orçamento por classe: `calc` e `model` (4 abertas cada, por cliente) | Um cliente com 4 chats lentos ainda submete cálculos |

### Porque a visão partilha a GPU com o chat

Num único servidor de modelos local, dois modelos em simultâneo podem disputar a mesma memória. Isto é uma **inferência**: a capacidade de VRAM do Acer não está declarada no repositório. Por isso a visão continua a pedir o lease de inferência do Core, como antes. Com vários servidores, o contrato de recursos permite separá-los (COMPUTE_EXPANSION_PLAN).

## 2. Evidência por requisito

| Requisito | Medição (modelo simulado) | Ficheiro |
|---|---|---|
| Um chat lento não bloqueia cálculos | Cenário F04: 29 053 ms → 4–9 ms. Sondas abertas com 1–100 chats: 65–98 % de erros → 0 % | `evidence/stage_b/before/f04.json`, `after_final/` |
| Análise documental pesada não bloqueia endpoints administrativos | Chamada autenticada `GET /admin/api/keys` durante uma visão de 15 s, **uma amostra por corrida**: 4 ms antes; 4 ms e 43 ms em duas corridas depois. O admin nunca esteve numa fila; a variação é de amostra única e não foi caracterizada. Durante 100 clientes de cálculo: ver BENCHMARK_RESULTS §5 | `before_slice2/worker_before.json`, `after_slice2/worker_after.json`, `after_final/extra.json` |
| Documentos CPU não esperam pela visão | `table.analyze` 503 → 200 em 74 ms; `pdf.read` 503 → 200 em 184 ms; `memory` pelo gateway 13,7 s → 4 ms | idem |
| Uma falha da GPU não para cálculos CPU | Modelo pendurado: cálculos com 100 % de erros → 0 % (p95 9–11 ms). Modelo em baixo: 0 % de erros antes e depois. `/ready` passa a declarar `capabilities.calculations: true` | `before/hung_down.json`, `after_final/load.json` |

## 3. Regras para motores novos (ConstruPilot)

O pedido (§10) pede infraestrutura e contratos para unidades, geometria, medições, áreas, volumes, materiais, revestimentos, orçamentos, PDF, IFC, DWG e BIM, **sem os implementar todos**. A regra de colocação é esta:

| Tipo de motor | Exemplos | Colocação | Porquê |
|---|---|---|---|
| Puro, curto (< ~10 ms), sem E/S | unidades, áreas, volumes, revestimentos simples, orçamento de poucas linhas | Rota `POST /v1/compute/<nome>` no Core, acrescentada **explicitamente** a `ROUTE_CLASS` como `compute`, com teste | Fica na classe `compute`, nunca atrás da inferência |
| Pesado ou com ficheiros | geometria IFC/DWG/BIM, medições a partir de plantas, PDF/OCR | Operação no worker, classe `cpu`, em `ISOLATED` (processo filho, prazo, morte da árvore) | Não bloqueia o loop do Core nem do gateway e é cancelável |
| Precisa de modelo | leitura de texto livre, visão | Classe `inference` e/ou worker `gpu` | Recurso escasso, protegido |

Cada motor novo precisa de:
- entradas Decimal validadas, com a mesma política de níveis de validação do Gate A (D-A4);
- uma resposta que diga `deterministic` só quando o motor calcula;
- testes de isolamento ao lado de `test_p2_stage_b_isolation.py`.

Nada disto altera contratos existentes.

**«Project Mastery».** Não encontrei nenhuma referência no repositório (`grep -ri mastery`). A compatibilidade que posso garantir é esta: só campos aditivos, listas explícitas e nenhum contrato alterado. Se houver um documento externo, deve ser comparado com esta secção antes da Etapa C.
