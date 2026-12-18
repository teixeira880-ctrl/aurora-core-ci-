# Aurora Construction 360° — estado (ramo `claude/construction-360`)

Executor: sessão de engenharia. Advisor consultado nas decisões estruturais. Nada aqui é produção comercial.
Base: `claude/omega-phase4` (Gate B / PR #1 por aprovar). `specialization/construction-lab` **não foi alterado**; integração proposta no PR #2 (rascunho, sem conflitos à data, empilhado sobre o PR #1).
Não foi criada uma segunda arquitetura: tudo assenta em `capability_catalog`, `model_registry`, `omega_pipeline`, `construction_math`, `tiling*`, `units`.

## Estado por secção do pedido (código / só dados / não iniciado)
| § | Tema | Estado | Onde |
|---|---|---|---|
| 2 | Continuidade, inventário de ramos | feito (análise) | ver "Inventário" abaixo |
| 3 | Mapa universal | **só dados** — 18 domínios, 250 nós | `aurora_unified/contracts/taxonomy.json` (validado por `capability_catalog.taxonomy()`) |
| 4 | Famílias Aurora | **código** (validação) | `aua_defs.FAMILIES`, usado pelos dois registos |
| 5–6 | Sistema de conhecimento + captação profissional | **código** (esquema + regras); 3 entradas, todas `internal_method` | `knowledge.py`, `knowledge/internal_methods.json` |
| 7 | Biblioteca de motores determinísticos | **código**, parcial: área/perímetro/paredes/vãos/rodapé, consumos+perdas+embalagens, totais de orçamento, cerâmica gen 1/gen 2 + corte | `construction_math.py`, `consumption.py`, `tiling*.py` |
| 8 | Impacto multidisciplinar | não iniciado (depende do grafo) | — |
| 9 | Grafo de construção | não iniciado; decisão abaixo | — |
| 10 | Motor de evidências | **código**, parcial: classes por valor (mais fraca das entradas) e por execução | `evidence.py`, `omega_pipeline.py` |
| 11 | Inteligência de plantas | **código** (Fase II): DXF ASCII, seleção manual de contorno fechado; PDF/DWG/IFC não iniciados | `plans_dxf.py` |
| 12 | Learning Lab | **avaliação real em CPU** (Fase II), 3 modelos pequenos; sem treino | `model_eval/REPORT.md` |
| 13 | Benchmark | **código + dados**, 0.2.0: 27 casos, todos sintéticos (0 reais) | `benchmark/cases.v0.json`, `aurora_unified/c360_benchmark.py` |
| 15 | Matriz ConstruPilot | **só dados** + teste de integridade | `construpilot_matrix.json` |
| 16 | Gate de licenças | existente (Fase IV), sem alterações | `docs/aurora-omega/licences/` |
| 17 | Segurança profissional | **código**: classes de risco; acima de `measurement` exige revisão registada (`Ledger.record_review`) | `aua_defs.RISK_CLASSES`, `omega_pipeline.py` |

## Fase II (Professional Construction Intelligence) — estado por secção
| § | Tema | Estado | Onde |
|---|---|---|---|
| 1 | Decisões (PR #1, deploy, hosts, licenças) | PR #1: CI verde, **bloqueado só pela revisão obrigatória** (autor = conta proprietária, 0 revisões; o estado combinado `pending` tem 0 estados, não há check pendente). Sem deploy. Host de pesos usado só para 3 modelos Apache-2.0 verificados por SHA-256 | — |
| 2 | Construction Lab | PR #2 (rascunho) → `specialization/construction-lab`; `merge-tree` sem conflitos; não fundido | PR #2 |
| 3 | Regras de medição | **código**: perfis por especialidade/obra/material/contrato/país/metodologia/norma/fabricante; limites `gt`/`ge`; por vão / total; inteiro / excesso; abstenção sem metodologia ou com perfis ambíguos | `measurement_rules.py`, `consumption.py` 0.2.0 |
| 4 | Motores | **código**: alvenaria (unidades + argamassa geométrica só maciça), perfis lineares, coberturas. Restantes (drywall placas/parafusos, isolamento, impermeabilização, escavação, cofragem, armaduras, redes, caixilharia...) **não iniciados**. Sem dimensionamento estrutural | `masonry.py`, `framing.py`, `roof.py` |
| 5 | Conhecimento | **código**: ingestão com licença declarada, normas só metadados, rascunhos `unreviewed`, valores de modelo `inferred`. **0 entradas externas PT/FR/UE**: os portais oficiais responderam com proteção anti-robô; não foi contornada | `knowledge_ingest.py` |
| 6 | Inteligência real | **inferência real** (llama.cpp, CPU, 28 casos): Qwen2.5-1.5B 6/28, Granite-3.3-2B 13/28, Qwen3-4B 17/28; uso de ferramentas 0/2 e consistência 0 em todos. Nenhum serve para cálculo. Plano GPU só escrito | `model_eval/` |
| 7 | Leitura de plantas | **código**: DXF (formato mais fiável disponível), escala por `$INSUNITS`, evidência sha256/handle/vértices; seleção **manual** declarada como tal | `plans_dxf.py` |
| 8 | Fluxo completo | **código**: Projeto→…→Verificação com paragem para confirmação humana da geometria; caso sintético reprodutível | `c360_flow.py`, `evidence/flow_demo_synthetic.json` |
| 9 | Benchmark | 27 casos sintéticos, 27/27; sem casos reais nem validação profissional; sem comparação com outros sistemas | `benchmark/cases.v0.json` |
| — | Licenças | tabela dos 13 componentes + 5 componentes de laboratório; **nenhuma aprovação alterada**; 4 dependem de inventário do Acer | `LICENCE_DECISIONS.md` |

## Fase III (Advanced Engineering and Real Intelligence): estado por secção

Legenda: **código** = implementado e testado; **dados/doc** = só dados ou documentação; **não iniciado**.

| § | Pedido | Estado | Onde |
|---|---|---|---|
| 1 | PR #1 pronto para revisão | **feito**: corpo do PR #1 com guia do revisor e ordem PR #1 → PR #2. Falta a **aprovação por um colaborador autorizado**. As proteções não foram tocadas | PR #1 |
| 2 | Modelos para GPUs profissionais | **código + dados**: `model_sizing.py` (pesos medidos e KV a partir do `config.json`; sem afirmar que cabe sem overhead declarado); 15 candidatos Apache-2.0/MIT com revisão fixada, ficheiro de licença completo com sha256 e marcador do texto-padrão (3 só com etiqueta, assinalados), critério de seleção e scripts de recolha versionados; perfis 24/48/96/141/288 GB × 1–8 GPUs, com configuração por papel (`CONFIGS_P3.json`: contexto 32k, 4 sequências, sem afirmar que cabe); 22 casos mais difíceis (`model_eval/cases.v1.json`) com commit **antes** de qualquer execução; linha de base real em CPU com modelos pequenos: 10, 7 e 5 em 22; nos 6 eixos de cálculo de medição em livro fechado, 0 acertos para os 3 modelos (`model_eval/REPORT_V1.md`). **Nenhum peso grande descarregado, nenhuma GPU contratada** | `models/SIZING_P3.md`, `model_eval/` |
| 3 | Aurora Engineering | **código**: `aua_defs.FAMILIES` inclui "Aurora Engineering". A proveniência técnica fica em `model_registry.py` (nome Aurora + atribuição upstream) | `aurora_unified/aua_defs.py` |
| 4 | Motores | **código**: `earthworks` (vala, poço prismoidal, perfis: Simpson e áreas médias; empolamento, compactação e reutilização declarados); `formwork` (área de contacto; vãos por regra); `rebar` (corte, dobras e emendas declaradas, massa por metro ou densidade, varões comerciais); `networks` (tubos, condutas, eletrodutos, cabos; bobinas); `openings_schedule` (caixilharia, vidro, carpintaria); `consumption 0.3.0` (cobertura de placas e rolos com sobreposições: isolamento, impermeabilização, gesso cartonado). Pavimentos, tetos, fachadas e argamassas: `consumption` com superfícies declaradas. Coberturas: `roof`. **Dimensionamento estrutural: recusado** (competência vazia, por decisão) | `aurora_unified/*.py`, `tests/test_omega_p3_engines.py` |
| 5 | Plantas | **código**: `plans.dxf.analysis` (camadas, contornos, divisões, paredes, vãos, cotas, associação cota–geometria, DIMLFAC, unidades; alturas nunca inferidas). **Investigação**: IFC e DWG compilados e IFC executado sobre as fixtures; PDF vetorial por fazer | `plans_dxf_analysis.py`, `plans/IFC_DWG_PDF.md` |
| 6 | Conhecimento | **código**: `knowledge_store.py` (SQLite + FTS5, importação **manual**, licença, versão, jurisdição e estado em cada resultado; normas só com prova de licença; revisões com 2 revisores distintos para `expert_reviewed`). **Nenhuma fonte real importada** | `knowledge_store.py`, `knowledge_ingest.py` |
| 7 | Benchmark | **dados + código**: +28 casos sintéticos (`cases.p3.json`): motores novos, análise DXF, geometria complexa, unidades ambíguas, dados contraditórios, documentos incompletos, erros de projeto, orçamento com 2 taxas de IVA, e um caso por especialidade coberta (tetos, pavimentos, gesso cartonado, fachadas, aterro, condutas, vidro, isolamento, impermeabilização, argamassas). Multidisciplinar: sem caso dedicado no benchmark, coberto pelo teste do fluxo v2. Total 55 casos, **reais = 0** | `benchmark/` |
| 8 | Fluxo ConstruPilot | **código**: `c360_flow_v2.py` cobre projeto → interpretação → confirmação humana dos elementos (com contradições reconhecidas) → atribuição manual dos vãos às divisões (declarada pelo utilizador) → geometria → medições → quantidades → materiais → orçamento → verificação → relatório. O orçamento usa preços declarados e foi testado com oráculo (2 latas × 20 € = 40,00 + IVA 9,20 = 49,20). Cada passo regista o tipo, o motor, a evidência, as limitações e o estado | `c360_flow_v2.py`, `plans/FLOW_V2_EXAMPLE.md` |
| 9 | Licenças | **dados/doc**: 7 v1 incondicionais e 6 condicionais às operações do worker (`pdf.read`, `ocr.read`, `vision.observe`) e ao RAG de demonstração, que o proprietário decide; cada operação é alcançada por várias rotas. O Pillow é carregado por qualquer operação de PDF ou OCR (nenhum é puramente experimental). Encontrada uma incoerência: o pypdfium2 só está em `requirements-lab.txt`; rascunho de avisos gerado só a partir de textos versionados (incompleto). **Nenhuma aprovação** | `licences/` |
| — | Matriz ConstruPilot | **não atualizada na Fase III**: cada linha nova exige citar linhas abertas do código da ConstruPilot, e esse código não foi aberto nesta fase. Os motores novos estão listados em `contracts/competences.json` | `construpilot_matrix.json` |
| 10 | Conhecimento profissional | **código**: `contributions.py` converte contribuições em perfis de medição, casos de erro frequente (testes), casos reais (autorização, anonimização e outro validador) e entradas de conhecimento não vinculativas. Estas entradas são guardadas no armazém (`Store.add_contribution`) e só chegam a `expert_reviewed` com 2 revisores distintos do contribuidor (testado); modelos fictícios em pt-PT | `contributions/`, `contributions.py` |

## Fase IV (Intelligence Ascension): estado por secção
| § | Pedido | Estado | Onde |
|---|---|---|---|
| 1 | Controlo de versões | Proteções intactas. Os PR #1 e #2 aguardam um revisor autorizado. **O acesso do tio ao repositório não foi confirmado**: a API de colaboradores está bloqueada pelo proxy e nenhum login foi inventado | PR #1, PR #2 |
| 2 | Contribuições | **Doc e código:** proposta de acordo para revisão jurídica. Separa titularidade, licença e direitos de terceiros. As contribuições anteriores ficam bloqueadas. A aprovação é recusada sem acordo registado | `contributions/ACORDO_CONTRIBUICAO_PROPOSTA.md`, `contributions.py` |
| 3 | Capacidades v1 | O pypdfium2 passou a dependência de produção, com revisão de licença e segurança (**não aprovado**). Lock de 23 dependências transitivas. Estado por capacidade | `requirements.txt`, `requirements.lock.txt`, `licences/REVISAO_PYPDFIUM2.md`, `CONSTRUPILOT_V1.md` |
| 4 | Licenças | Inventário dos 13 componentes, avisos de terceiros (rascunho), crates do pydantic_core e vulnerabilidades no PyPI. **Nenhuma aprovação.** O Commercial License Gate mantém-se | `licences/` |
| 5 | Modelos | Fórmula de KV **validada por medição real** (llama.cpp, 3 contextos, coincidência exata); buffer de computação medido (47 % do KV a 32k). Benchmark em GPU **preparado, não executado**. **Por fazer:** novos candidatos, bytes FP8/NVFP4, contabilidade em GPU | `models/kv_validation/`, `models/gpu_bench/` |
| 6 | Inteligência coletiva | **Executado (real, CPU):** utilização de ferramentas com 12 casos registados antes da execução. Seleção até 8/8; cumprimento dos contratos até 1/8; 0 números sem motor | `model_eval/tooluse/REPORT_P4.md` |
| 7 | Knowledge | **Código:** verificação de fidelidade das citações às fontes, guia de importação manual e modelo de metadados. **Nenhum documento real importado** | `knowledge/` |
| 8 | Projetos | **Código:** proposta automática e verificável de atribuição de vãos a divisões (`plans.dxf.analysis` 0.2.0), confirmação no fluxo v2 e SVG de proveniência de cada medição | `plans_dxf_analysis.py`, `c360_flow_v2.py`, `plan_provenance.py` |
| 9 | Motores | Mapa das áreas contra os motores e casos existentes. **Nenhum motor novo, nenhum duplicado.** Lacuna: betão de vigas e pilares no motor existente | `MAPA_MOTORES_P4.md` |
| 10 | Falhas intermitentes | 5 causas documentadas: (1) corrida do limite de concorrência por chave, **corrigida**; (2) OCR sob carga, **não resolvido** (a resposta passou a ser honesta); (3) `opentelemetry-api` 1.46.0 incompatível com o FastAPI 0.165.0, **corrigido** com versão fixada; (4) worker 14/15 na Fase III, hipótese; (5) colisão de hash no limitador de falhas de autenticação, **corrigida** com count-min de profundidade 2. Cada correção tem teste determinístico ou reprodução | `evidence/FALHAS_INTERMITENTES_P4.md` |
| 11 | Multimédia | Configuração do FFmpeg em LGPL proposta e verificador testado. O `rc_creative` usa x264 (GPL): não é distribuível comercialmente hoje | `multimedia/` |
| 12 | Benchmark | Desenho em 5 camadas; L1, L3, L4 e L5 executadas; L2 bloqueada (sem fontes reais) | `benchmark/BENCHMARK_CAMADAS_P4.md` |
| 13 | ConstruPilot v1 | O que funciona com fixtures e o que bloqueia. **Sem deploy** | `CONSTRUPILOT_V1.md` |

## Resultados medidos (contentor Linux, Python 3.13 e 3.12; não é o Acer)
- Fase II: regressão Gate B completa + `test_omega_*` (3.13 e 3.12) + benchmark 0.2.0 (27/27, todos sintéticos) em `evidence/REGRESSION_<commit>.txt` e `evidence/benchmark_0.2.0_<commit>.json`; o ficheiro mais recente corresponde ao último commit de código. Testes ignorados: catálogo Omega ausente neste ramo (fail-closed) e, em 3.12, o oráculo ezdxf (não instalado).
- CI (`gate-b-ci.yml`): corre agora através do PR #2. O CI **não instala o ezdxf**: o oráculo DXF só correu localmente em 3.13.
- Fase I (histórico): benchmark semente 9/9 em 68d9c4b (`evidence/REGRESSION_68d9c4b.txt`).
- Classe de todos os resultados: `exploratory`. Nenhum é `authorised`, porque nenhuma capacidade está VALIDATED.
- Limites: o leitor DXF só foi testado em ficheiros sintéticos escritos pelo ezdxf (nenhum desenho real). Fase III: o armazém de conhecimento persiste em SQLite local (não versionado); **nenhuma fonte real foi importada**.

## Decisões e limites
- **Consumos**: um só motor genérico. Rendimento, demãos, espessura, perdas, embalagem e regra de dedução de vãos são entradas obrigatórias. O rendimento pode vir em consumo (l/m²) ou em cobertura (m²/l, invertido exatamente). Não há valores por defeito: **um valor ausente nunca é preenchido** (testado). Um valor fornecido, mesmo igual a um valor por defeito da ConstruPilot (p. ex. 10 m²/L), é aceite como declarado e mantém a classe de evidência da sua fonte (sem fonte → `unverified`). A verificação reseleciona os vãos deduzidos, reconta em Decimal a partir do rendimento declarado e confirma o intervalo de embalagens.
- **Grafo (§9)**: proposta de desenho, **não avaliada**: começar por um modelo relacional (SQLite: `element`, `relation`, `revision`, com ids estáveis e histórico) e só considerar uma base de grafos se as consultas de impacto o exigirem. Nada implementado nem medido.
- **Matriz**: a necessidade comercial é **inferida do código** da ConstruPilot (clone só de leitura). Só são citadas linhas abertas pelo executor. A ConstruPilot não foi alterada.
- **Benchmark**: avalia apenas motores determinísticos. Não compara a Aurora com outros sistemas nem declara superioridade.

## Inventário (resumo)
"Construction Intelligence" e "Project Mastery" existem só em documentação. "Aurora Reality" e "Construction Lab" não têm código em nenhum ramo. Não existia código de consumos ou revestimentos na Aurora, logo não há duplicação.

## Decisões pendentes do proprietário
0. **(Fase IV)** Por autorização do proprietário, foram transferidas para o PR #1 (`eb37cd3`, CI verde) duas correções e a estabilização do respetivo teste: `opentelemetry-api<1.46`, o limitador count-min e o teste determinístico. O PR #2 foi sincronizado (`e32580b`). Com nova autorização, foi também transferida a correção da corrida no limite de concorrência (`app.py`, PR #1 `1b3a841`).
   - Mantém a verificação antecipada (rejeição antes de receber o corpo) e acrescenta a verificação autoritativa sem `await` antes da reserva.
   - Evidência no PR #1: `docs/engineering/phase2/evidence/fixes_2026-12-04/README.md`, secção 4. O teste determinístico falha 10/10 antes e passa 10/10 depois; nos testes de stress, entram 200/200 pedidos antes e 3/3 depois; latência equivalente.
   - O PR #2 foi sincronizado com esse desenho, que substitui o `b352cf5`.
1. PR #1: aprovação por uma segunda conta com permissão de escrita, ou alteração da regra pelo proprietário (o executor não toca no ruleset).
2. Os 13 componentes do manifesto (`LICENCE_DECISIONS.md`); 4 dependem de inventário do Acer (autorização própria).
3. PR #2: revisão e ordem de integração (PR #1 primeiro).
4. Regras de dedução: a semântica é agora configurável; falta a metodologia real de cada cliente/caderno de encargos (não se assume a da ConstruPilot).
5. Casos reais com validação profissional para o benchmark.
6. Fontes de conhecimento autorizadas (documentos de fabricante com licença declarada), já que os portais legais bloqueiam acesso automático.
7. Logins GitHub do revisor do PR #1 e do responsável pelo Construction Lab, para coordenação.
8. Licença das contribuições profissionais (termos em que ficam na Aurora).
9. Escolha de modelo grande e GPU: aprovação da licença por item, avaliação em `cases.v1.json` e autorização de custos.
10. Fixture DWG autorizada e IFC reais anonimizados para testar os caminhos propostos.

## Verificações posteriores (instruções, Fase IV §1)
1. **CI do PR #2:** `gh api repos/angelocunha95-cell/aurora-core/commits/<head>/check-runs`. Os três jobs devem dar success. Se falhar, ver `evidence/FALHAS_INTERMITENTES_P4.md` antes de repetir: **nunca repetir às cegas**.
2. **CI do PR #1:** em `eb37cd3` os três jobs deram success (run 47406920309; o CI instalou o `opentelemetry-api` 1.45.3). Evidência em `docs/engineering/phase2/evidence/fixes_2026-12-04/`. A corrida no limite de concorrência continua no PR #1 e pode causar falhas intermitentes do phase2. Para medir o limitador: `python docs/engineering/phase2/tools/limiter_collision_check.py [authlimit_antigo.py]`.
3. **Dependências:** `pip install -r requirements.txt pypdfium2==5.15.2` num ambiente limpo e `pip freeze` comparado com `requirements.lock.txt`. Qualquer diferença exige rever licenças e vulnerabilidades (`licences/make_inventory_p4.py`).
4. **Regressão local:** `bash docs/engineering/phase2/tools/run_gate_b_regression.sh <python> <dir>`. Sob carga: `repro_phase2.sh <python> <dir> 10 8`.
5. **Utilização de ferramentas:** `run_tooluse.py --check-gold` deve dar 8 OK antes de qualquer execução de modelos. Novos casos ou protocolo: commit **antes** de correr.
6. **Conflitos com `specialization/construction-lab`:** `git merge-tree --write-tree origin/specialization/construction-lab HEAD` antes de qualquer merge.
