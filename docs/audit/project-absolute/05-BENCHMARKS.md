# Relatório de benchmarks

**Regra.** Cada número está classificado como **EXEC** (executado aqui), **SIM** (executado aqui com stub de modelo) ou **HIST** (relatado pelo Codex ou pelos documentos e não reproduzido). Nenhum benchmark de qualidade ou de velocidade de modelos foi executado nesta auditoria: não há GPU nem Ollama.

## 1. Executados nesta auditoria

### 1.1 Correção do cálculo (EXEC, `audit_probe.json` → A)

Os valores esperados foram calculados de forma independente com `fractions.Fraction`.

| Entradas (área, espessura cm, extra %) | Resultado | Exato |
|---|---|---|
| 240, 18, 7 | 46.224 | sim |
| 1, 1, 0 · 0.1, 0.1, 0 · 12.5, 20, 5 · 1e6, 30, 10 · "100.10", "15.5", "2.5" | — | 5/5 sim |
| 0 (área e espessura), negativos, NaN, Infinity, "abc", `true`, 1e308, extra 1e6 (10 casos) | 400 | rejeitados corretamente |
| 10 m², **5000 cm** | 200 (500 m³, exato) | aceite: falta limite de plausibilidade (F09) |

### 1.2 Concorrência no caminho determinístico, sem inferência (EXEC, `audit_probe.json` → C)

Uma chave com `max_conc=64`. Os pedidos foram lançados em simultâneo a partir de um cliente.

| Pedidos simultâneos | 200 | 503 | p50 | p95 | Débito |
|---|---|---|---|---|---|
| 4 | 4 | 0 | 12,0 ms | 12,2 ms | 284 rps |
| 32 | 13 | 19 | 41,3 ms | 64,8 ms | 414 rps |
| 128 | 110 | 18 | 198 ms | 340 ms | 312 rps |
| 12 com a chave por omissão | 7 | 429 × 5 | — | — | limite `max_conc` por omissão |

Os rótulos no JSON (`concurrency_1/8/32`) são o fator n, com n×4 pedidos. Os 503 atribuem-se à lane `heavy` (2 ativos + 6 em espera, `lane.py:46`) **por leitura de código**: os corpos das respostas não foram registados. A variação entre 32 e 128 pedidos depende do momento em que cada pedido chega e não foi repetida estatisticamente.

### 1.3 Cálculo sob carga de chat (SIM, `stub_model_probe.json` → E)

| Situação | Latência do cálculo |
|---|---|
| Em repouso | 10 ms |
| Com 2 chats de 15 s em curso (stub) | **29 059 ms** |

### 1.4 Motores e plantas (EXEC)

- IFC: 9/9 fixtures (m, cm, mm, dm, µm, km, 3D, aberturas).
- DWG sintético: inventário completo.
- `/v1/aurora/run` com plantas devolve `measurement_authorized=false` (`plans_probe_linux.json`).

### 1.5 Suites de teste (EXEC)

Smoke OK; SSE 12/12; revogação 9/9; autenticação administrativa 43/43; Supervisor 50/52; laboratório 100/101.

## 2. Resultados históricos (HIST, não reproduzidos)

Os documentos `AURORA_*` e os relatórios do Codex contêm valores de latência, de qualidade e contagens de testes, em suites de 39 a 82 testes. Há contradições entre eles (F26). **Não foram reproduzidos e não devem fundamentar decisões de investimento.**

## 3. Benchmarks independentes propostos (antes de qualquer compra)

| # | Benchmark | Métrica | Critério de aceitação | Custo estimado |
|---|---|---|---|---|
| B1 | **Medições ConstruPilot**: 50 casos reais (enunciados PT com unidades mistas, formato 1.240,5, mm/cm/m) com respostas de referência calculadas por um engenheiro | % corretos; % abstenções; **% errados com rótulo `deterministic`** | Errados com rótulo `deterministic` = **0**; abstenção ≤ 20 % | Tempo interno |
| B2 | **IFC/DWG reais**: 10 projetos de clientes; quantidades comparadas com medições manuais | Erro relativo por classe (paredes, lajes, vãos) | ≤ 1 % nas quantidades autorizadas | Tempo interno |
| B3 | **Débito de inferência**: carga sintética (prompt 1 k, saída 300 tokens) em GPU alugada | Tokens/s, p95 TTFT e utilizadores simultâneos por GPU com p95 < 5 s | Medir; sem limiar fixo | 1–2 k€ (aluguer à hora) |
| B4 | **Qualidade de modelos**: 200 tarefas PT (extração, resumo, classificação, raciocínio) nos modelos locais do manifesto e numa API externa | Exatidão por tarefa e custo por 1 k tarefas | Escolha do router por tarefa | ≤ 300 € de API |
| B5 | **Isolamento multiempresa**: depois da implementação, testes automáticos entre organizações | Fugas | 0 | Tempo interno |

Os benchmarks B1 e B2 exigem dados reais do ConstruPilot, que não estão neste repositório.
