# Recuperação de memória — protocolo memory-recall-v1

Conjuntos pt-PT escritos pelo executor em `ops/bench/memory/`:
- **dev**: `recall_set_v1.json`, 25 notas e 52 perguntas, sha256 `01a015fa…`.
- **teste**: `recall_set_v1_test.json`, 20 notas e 44 perguntas, sha256 `9ef1edaf…`. Foi escrito antes de qualquer afinação.

**Objetivo pré-registado:** acertos lexicais + acertos em paráfrases + abstenções em negativas − perguntas com notas erradas.

**Embeddings:** bge-m3, exportação ONNX oficial (revisão `5617a9f6…`), com pooling CLS e onnxruntime em CPU. A licença MIT consta só do cartão do modelo, porque o repositório não tem ficheiro LICENSE.

| Ficheiro | Conteúdo |
|---|---|
| `recall_v1_lexical.json` | Baseline lexical no dev |
| `recall_v1_dev_hybrid_sweep.json` | Varrimento no dev. Par escolhido: limiar 0,60, piso 0,60 (objetivo 45) |
| `recall_v1_test_hybrid.json` | Par congelado, corrido uma vez no teste: objetivo 35 |
| `recall_v1_test_lexical.json` | Lexical no teste: objetivo 22 |

**Métrica pré-registada no teste:** objetivo 35 contra 22 do lexical.

**Análise post hoc** (`ops/bench/memory/paired_posthoc.py` → `recall_v1_test_paired_posthoc.json`; não foi pré-registada): o híbrido acertou 37/44 e o lexical 25/44. Em 13 perguntas só o híbrido acertou e em 1 só o lexical (McNemar exato p = 0,0018).

**Nota sobre o método:** com o par congelado (limiar = piso = 0,60), uma nota só é devolvida se o cosseno for ≥ 0,60. A regra lexical não altera o resultado, por isso na prática a seleção é só por embeddings.

**Falhas do híbrido no teste:**
- 5 paráfrases;
- 2 negativas com nota errada: "Como se chama o meu cão?" num conjunto sem cão e "Qual é a minha comida preferida?".

**Limites:** os conjuntos são pequenos e foram escritos pelo executor. A medição foi feita em CPU neste contentor. As notas têm no máximo 512 tokens para o embedding, e notas mais longas não foram medidas. O método está ligado no worker, mas desligado por defeito (`AUA_MEMORY_EMBED_DIR`). Ativá-lo no Acer exige instalar o modelo, o que precisa de autorização. Os tempos de arranque a frio estão em `coldstart_cpu.txt`.
