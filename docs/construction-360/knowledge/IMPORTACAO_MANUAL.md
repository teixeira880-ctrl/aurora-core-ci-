# Aurora Knowledge: importação manual de documentação autorizada (Fase IV, §7)

**Estado:**
- experimental;
- **nenhum documento real foi importado nesta fase**;
- não houve recolha automática (scraping), nem contorno de bloqueios de acesso: os portais EUR-Lex, DRE e Legifrance devolvem páginas anti-robô e não foram usados.

## 1. O que já funciona (testado com documentos fictícios)
| Função | Onde | Teste |
|---|---|---|
| Importação persistente com fonte, licença, versão, jurisdição, língua e data obrigatórias | `aurora_unified/knowledge_store.py import` | `tests/test_omega_knowledge_store.py` |
| Barreira de licenças: sem licença não entra. Uma norma sem evidência de licença fica só com metadados | `knowledge_ingest.register_source` | idem, e `test_omega_knowledge_ingest.py` |
| Pesquisa FTS5/BM25 com proveniência (fonte, página, licença, estado de validação). Excertos só quando a licença os permite | `knowledge_store.py search` | idem |
| **Fidelidade às fontes (novo na Fase IV):** cada citação `{sha256, page, quote}` é verificada contra o texto guardado da página citada | `knowledge_store.py verify` | `test_faithfulness_of_cited_quotes` |
| Revisão por pessoas. Contribuições profissionais sem acordo registado não podem ser aprovadas | `Store.review` | `test_omega_contributions.py` |

**Limites:**
- A verificação de fidelidade é **lexical**: uma paráfrase dá `not_found` e exige revisão humana.
- Uma citação com menos de 12 caracteres não prova nada (`quote_too_short`).
- A pesquisa é lexical (BM25). Os embeddings bge-m3 existem no servidor do Core (`server/main.py`, rota de embeddings via Ollama), mas **não estão ligados ao `knowledge_store`**. A pesquisa semântica é obrigatória na v1 (§3) e é um bloqueio da ConstruPilot v1.

## 2. Procedimento de importação
1. Obter o documento por um canal autorizado: download manual pelo proprietário, fornecimento pelo fabricante, ou assinatura de normas.
2. Se for PDF, extrair o texto fora da Aurora (`pdftotext -layout doc.pdf doc.txt`) e guardar o sha256 do PDF em `original_sha256`.
3. Preencher `meta.template.json` para o documento. **A licença é declarada por uma pessoa**, com `storage` e `excerpts` como os termos permitem.
4. Importar: `python knowledge_store.py import --file doc.txt --meta doc.meta.json --by <quem>`.
5. Rever as entradas estruturadas (duas revisões) antes de qualquer uso como base de uma resposta.

## 3. O que o proprietário tem de fornecer
Para cada categoria: documentos e respetiva licença. Nada disto foi obtido pelo executor.

| Categoria | PT | FR | EU | Licença habitual (a confirmar caso a caso) |
|---|---|---|---|---|
| Fichas técnicas e manuais de aplicação de fabricantes | sim | sim | — | Termos do fabricante; muitas vezes permitem uso, mas não redistribuição |
| Datasheets e DoP (declarações de desempenho, Reg. UE 305/2011) | sim | sim | sim | Idem |
| Métodos construtivos e patologias (guias LNEC, CSTB, outros) | sim | sim | — | Normalmente protegidos: só metadados, salvo licença |
| Regulamentação publicada em jornal oficial (DRE, JORF, JOUE) | sim | sim | sim | Textos legais; confirmar as condições de reutilização de cada portal. **Download manual** |
| Normas (NP, NF, EN, DTU) | sim | sim | sim | **Licenciadas** (IPQ, AFNOR, CEN): é obrigatória `licence.evidence` (contrato, titular, âmbito) |
| Conhecimento profissional validado | sim | sim | — | Acordo de contribuição (`contributions/ACORDO_CONTRIBUICAO_PROPOSTA.md`) assinado |

## 4. Avaliação de fidelidade numa resposta
Uma resposta que cite conhecimento deve trazer a lista das citações `{sha256, page, quote}`, e `verify` deve dar `faithful: true`. Se alguma citação não estiver suportada, a resposta é marcada para revisão humana. Ainda não está ligado ao orquestrador; é o passo seguinte, sem documentos reais para o medir.
