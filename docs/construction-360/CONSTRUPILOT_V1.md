# ConstruPilot v1: fluxo comercial mínimo, o que funciona e o que bloqueia (Fase IV, §13)

**Estado global: EXPERIMENTAL. Não é uma versão comercial. Não houve deploy e nenhum deploy está autorizado.**

**Legenda de evidência:**
- **funcional (fixture):** executado de ponta a ponta sobre fixtures sintéticas, com testes;
- **parcial:** funciona apenas para um subconjunto;
- **bloqueado:** depende de algo que não existe ou não foi autorizado.

**Nenhum passo foi validado com projetos reais nem por profissionais.**

| # | Passo | Implementação | Estado | Evidência | Bloqueios para v1 comercial |
|---|---|---|---|---|---|
| 1 | Projeto (entrada) | DXF (ezdxf); PDF (`pdf.read` via pypdfium2, com OCR do Tesseract); imagens; IFC e DWG em `engines/` (.NET) | **parcial** | `test_omega_plans_analysis.py`, `phase2_test.py` | Sem fixture DWG (motor compilado, nunca executado). IFC: `plans.ifc.spaces` mede IfcSpace extrudidos (exportações do Revit: IFC2X3 de 2011, 311 de 327 espaços; IFC4 de 2020, 48 de 48; iguais ao núcleo do IfcOpenShell; outras ferramentas de autor por testar; experimental, não ligado); paredes e vãos não medidos. PDF vetorial e digitalizado sem extração de geometria. **OCR sob carga de CPU excede o tempo** (`evidence/FALHAS_INTERMITENTES_P4.md`) |
| 2 | Interpretação | `plans.dxf.analysis` 0.2.0: escala, camadas, divisões, paredes, vãos, cotas | **funcional (fixture DXF)** | `test_omega_plans_analysis.py` (com proposta de atribuição de vãos a divisões) | Só DXF. Rotações não ortogonais dão `not_assessed` |
| 3 | Geometria | `plans.dxf.room_outline`, aritmética exata (Fraction) | **funcional (fixture DXF)** | B-DXF-001..004, B3-DXA-001..004 | Idem |
| 4 | Confirmação | `c360_flow_v2`: passos `human` obrigatórios; atribuição de vãos por proposta confirmada ou manual, com comparação | **funcional (fixture)** | `test_omega_flow_v2.py` (6 testes) | Não existe interface de utilizador: a confirmação é feita por JSON |
| 5 | Medições | `construction.room.measurements` e motores do `MAPA_MOTORES_P4.md` | **funcional (fixture)** | benchmarks v0 e p3, `evidence/benchmark_p3_*.json` | Lacuna: betão de vigas e pilares |
| 6 | Materiais | `construction.coverings.consumption` e restantes motores, com taxas **declaradas** | **funcional (fixture)** | B3-CO-*, B-RULE-* | **Não há fontes de fabricante reais importadas** (`knowledge/IMPORTACAO_MANUAL.md`): todas as taxas são declaradas pelo utilizador |
| 7 | Quantidades | idem (embalagens, perdas declaradas) | **funcional (fixture)** | idem | idem |
| 8 | Orçamento | `construction.quote.totals` (HT, IVA por taxa, TTC exatos) | **funcional (fixture)** | B-B-001, B3-BUD-001, T07 | **Sem base de preços**: os preços são declarados |
| 9 | Verificação | Verificação independente no `omega_pipeline` (recálculo algébrico); `downstream_allowed: false` | **funcional** | `test_omega_pipeline.py` | Sem verificação por um profissional (exigida para uso comercial) |
| 10 | Relatório | `make_flow_v2_example.py`: Markdown e SVG de proveniência visual de cada medição | **funcional (fixture)** | `plans/FLOW_V2_EXAMPLE.md`, `plans/FLOW_V2_PROVENANCE.svg` | Sem PDF de relatório comercial nem marca |

## Capacidades obrigatórias do §3: estado
| Capacidade | Estado | Nota |
|---|---|---|
| Leitura de PDF | funcional | pypdfium2 em `requirements.txt` (revisão em `licences/REVISAO_PYPDFIUM2.md`, **ainda não aprovado** pelo proprietário) |
| OCR | funcional, **não fiável sob carga** | Limite de 15 s por página; a abstenção é honesta |
| Análise de imagem | laboratório (`rc_vision`) | O modelo de visão não está aprovado (Commercial License Gate) |
| Pesquisa documental | funcional (BM25 no `knowledge_store`) | Sem documentos reais |
| Pesquisa semântica | **bloqueada para a v1** | Os embeddings bge-m3 existem no Core (`server/main.py`), mas **não estão ligados ao `knowledge_store`** |
| Interpretação de plantas | parcial (só DXF) | — |
| Extração geométrica, medições, quantidades, orçamento | funcional (fixture) | — |
| Conhecimento especializado | **bloqueado** | Faltam fontes autorizadas e o acordo de contribuição assinado |
| Verificação de resultados | funcional (algébrica) | A verificação profissional falta |

## Bloqueios que só o proprietário pode levantar
1. Aprovação das licenças dos 13 componentes (`licences/CLASSIFICACAO_V1.md`). Nenhum está aprovado; o Commercial License Gate mantém-se.
2. Projetos reais autorizados e anonimizados, e um profissional que valide os resultados (§12).
3. Documentação de fabricantes e normas com licença (§7).
4. Acordo de contribuição revisto por jurista e assinado (§2).
5. Revisão independente dos PR #1 e #2 por um colaborador autorizado (§1).
6. Decisão sobre o OCR sob carga (§10) e sobre o FFmpeg, que é secundário (§11).
