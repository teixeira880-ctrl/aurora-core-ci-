# Revisão do Advisor

O Advisor é um revisor independente que vê todo o histórico de trabalho do executor. A sua identidade de modelo não é verificável a partir do repositório e fica registada apenas como "Advisor". Houve duas consultas nesta fase.

## Consulta 1 — antes dos documentos de arquitetura (após o checkpoint `f3a8ce5`)

| Ponto | Decisão | Resultado |
|---|---|---|
| O código dos modelos estava marcado `n/a` | **adotado** | passou a "not assessed / unverified"; `check()` rejeita `n/a` em modelos candidatos |
| Traçar modelos-base | **adotado** | **colqwen2.5-v0.2** fica `BLOCKED` (base Qwen2.5-VL-3B sob a Qwen Research License, "non-commercial purposes only"); **ERNIE-5.5-Flash-Preview** fica `BLOCKED` (a licença da base exclui a UE); **nomic-embed-text-v2-moe** vai para revisão (base sem licença declarada) |
| Mistral Large 4 tinha um check `blocked` com estado de revisão | **adotado** | a superfície pública da Aurora (`registry.py` SPEC: `chat.completions`, `responses`, `messages`) corresponde à definição de MaaS, por isso fica `BLOCKED`; nova regra em `check()`: um check `blocked` obriga a `BLOCKED`/`RESEARCH_ONLY` |
| Afirmações de memória nas razões | **adotado** | marcadas "unverified:"; acrescentada a regra opencv (LGPL embutida passa a revisão) a todas as bibliotecas |
| Campos em falta e 45 domínios | **adotado** | campos `assessment`; maturidade e parâmetros a partir dos metadados do Hub (não VRAM); domínios numerados com tabela de cobertura |
| `--require-approval` não ativo no CI | **adotado** (como declaração) | o README e o relatório dizem que a aprovação documental é hoje um aviso |
| Guardar os geradores | **adotado** | `tools/build/` |
| `catalog_id` como chave única; estender em vez de duplicar; citar o contrato de computação por commit | **adotado** | `MODEL_REGISTRY_ARCHITECTURE.md`, `CAPABILITY_REGISTRY_ARCHITECTURE.md`, `COMPUTE_ARCHITECTURE.md` |
| Sem números de VRAM ou benchmark de memória | **adotado** | `HARDWARE_REQUIREMENTS.md` não tem números |

## Consulta 2 — revisão final (após `46ba649`)

| Ponto | Decisão | Resultado |
|---|---|---|
| Modelos instalados (nível 0) sem rastreio de base | **adotado** | 6 bases obtidas, todas Apache-2.0 nos metadados da ficha. bge-m3, qwen3-4b-instruct-2507 e qwen3-vl-4b-instruct não declaram base |
| Varrimento sistemático de fichas e `config.json` | **adotado parcialmente** | 80 modelos condicionais varridos (`tools/card_sweep.py`); menções resolvidas para dots.ocr, Hy3 (Apache-2.0 no texto), FLUX.2-klein (só a variante 4B é Apache) e Mistral-Embed; a menção "non-commercial" em Molmo3 ficou por resolver e está registada como condição. Modelos noutros estados não foram varridos |
| O filtro das prioridades só considera os pesos | **adotado** | declarado no documento; nota sobre MinerU (pesos versus pacote) |
| Afirmações não fundamentadas em `CONSTRUPILOT_PRIORITIES` | **adotado** | MinerU s.2 lida (aplica-se a qualquer serviço online); "mais completa" passou a juízo do executor; DUSt3R/MASt3R corrigidos para "em revisão" |
| Nome do projeto no User-Agent enviado a serviços externos | **adotado** | substituído por um nome genérico; os pedidos anteriores usaram o nome antigo |
| Contagem de textos | **adotado** | 111 textos de fontes oficiais, mais 88 de wheels |
| Varrimento de `auto_map` e formatos sem safetensors | **adotado** | 13 modelos com código remoto; 13 repositórios sem índice safetensors (`SECURITY_MODEL.md` §3) |
| Identificadores de modelo nos ficheiros | **verificado** | nenhum nos documentos, ferramentas, catálogo ou evidências |

## Não adotado

Nenhum ponto foi rejeitado. As limitações que ficam estão registadas no README e na secção "Não validado" de cada documento.
