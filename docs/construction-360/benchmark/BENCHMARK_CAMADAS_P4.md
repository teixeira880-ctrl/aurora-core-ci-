# Benchmark por camadas (Fase IV, §12): desenho e estado

**Regra:** os critérios ficam fixados (commit) **antes** de cada execução. Qualquer alteração depois de ver resultados é documentada aqui e obriga a voltar a correr a avaliação. Nenhum resultado desta página vem de projetos reais.

| Camada | O que se mede | Implementação | Estado |
|---|---|---|---|
| L1. Modelo sozinho | Respostas em livro fechado | `model_eval/run_eval.py` sobre `cases.v1.json` (22 casos) | **Executado na Fase III** (CPU, 3 modelos pequenos): 10, 7 e 5 em 22; 0 nos eixos de cálculo (`model_eval/REPORT_V1.md`) |
| L2. Modelo e conhecimento recuperado | Fidelidade às fontes; abstenção quando a fonte não cobre a pergunta | `knowledge_store.search` e `verify_claims` | **Não executado**: não há documentos reais autorizados (`knowledge/IMPORTACAO_MANUAL.md`). Medir com documentos fictícios só mediria a infraestrutura |
| L3. Modelo e ferramentas | Seleção correta, qualidade dos argumentos (contrato), pedido de esclarecimento, recusa fora de âmbito, números sem motor | `model_eval/tooluse/run_tooluse.py` sobre `cases.tooluse.v1.json` (12 casos; casos e valores de referência registados antes de qualquer execução) | **Executado na Fase IV** (inferência real em CPU): ver `model_eval/tooluse/REPORT_P4.md` |
| L4. Modelo, ferramentas e motores determinísticos | Resultado numérico correto, calculado só pelo motor | O mesmo harness: os argumentos do modelo são executados pelo `omega_pipeline` e o valor é comparado com o oráculo | **Executado na Fase IV** (incluído em L3: `result_correct`) |
| L5. Verificação independente | Recálculo algébrico; `downstream_allowed: false` | `omega_pipeline` (verificação de cada motor); benchmark determinístico v0 e p3 (55 casos) | **Executado** (motores); verificação profissional **não existe** |

## Métricas e onde estão
| Métrica | Fonte |
|---|---|
| Precisão numérica | `result_correct` (L4) e oráculos dos benchmarks v0/p3 |
| Raciocínio | L1 (`cases.v1.json`, eixos de raciocínio) |
| Utilização de ferramentas | `selection_rate`, `args_contract_rate`, `first_try_correct` e `repaired` (L3) |
| Conhecimento técnico | L1. L2 está bloqueado sem fontes |
| Interpretação de plantas | `plans.dxf.analysis` (B3-DXA-*). Não há caso com modelo |
| Abstenção correta | `clarification_ok` e `decline_ok` (L3); casos de recusa dos benchmarks |
| Consistência | **Não medida**: temperatura 0 com seed fixa. Repetições com temperatura > 0 ficam para a GPU |
| Rastreabilidade | Proveniência por passo no fluxo v2 e no SVG de proveniência |
| Desempenho | `seconds` por caso (CPU de laboratório; não representa uma GPU) |
| Custo por tarefa | **Não medido**: inferência local, sem fornecedor pago aprovado |

## Preparação para projetos reais (§12)
1. Projeto autorizado e anonimizado (acordo de contribuição, cláusula 6, ou autorização do dono da obra).
2. Medição de referência feita por um profissional independente do autor, com proveniência (`real_case` em `contributions.py`).
3. Caso registado (commit) antes de correr a Aurora. O resultado classifica-se em `exploratory` ou `authorised`, conforme o estado da capacidade.
