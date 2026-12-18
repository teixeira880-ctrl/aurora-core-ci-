# Evidência de IA real — Fase III (CPU, contentor)

**Classificação:** inferência real, pesos GGUF reais, llama.cpp 0.3.38, **CPU de 4 núcleos, 15 GB RAM, sem GPU, contentor de desenvolvimento**.
Não é o servidor Scaleway nem o Acer; não é o runtime de produção. Não prova qualidade de produção.
Script: `ops/dev/real_ai_probe.py` (verificadores automáticos por tarefa; temperatura 0). Dados brutos: `evidence/real_ai_probe_cpu.json`.

| Modelo (ficheiro) | Passou | Mediana tok/s | Carga | RSS máx. |
|---|---|---|---|---|
| Qwen2.5-1.5B-Instruct Q4_K_M | 1/8 | 17,2 | 39,5 s | 1,8 GB |
| Granite-3.3-2B-Instruct Q4_K_M | 3/8 | 11,4 | 50,5 s | 2,9 GB |
| Qwen3-4B Q4_K_M (`/no_think`) | 7/8 | 6,9 | 87,3 s | 4,5 GB |

Tarefas (8): chat PT-PT, 3 de raciocínio, código (função Python executada em subprocesso isolado com testes), 2 de leitura de DXF resumido (área/perímetro), extração de fatura para JSON.
Custo monetário: 0 (CPU local); tempo total ≈ 10 min.

## Limitações (declaradas)
- Amostra de 8 tarefas: **indicativa, sem significância estatística**; não substitui os benchmarks independentes (T3: reasoning/code/general).
- `reason_3` tem enunciado deficiente (autor do teste); o verificador `eng_2` do Qwen3-4B falhou provavelmente por truncagem (`max_tokens=100`, resposta a meio do cálculo) — não é prova de erro de cálculo. Ambos devem ser corrigidos numa repetição; não foi repetido para não ajustar o teste ao resultado.
- O Qwen3-4B usado é o híbrido, **não** o 2507 instruct do Acer (ver `ops/dev/ollama_llamacpp_adapter.py`).
- Qwen2.5-1.5B falhou no chat PT-PT (usa "concreto"): mostra que modelos pequenos não cumprem PT-PT de forma fiável.
- **Imagem, vídeo, 3D, voz: NÃO executados** (exigem GPU; não há aqui). Nenhum resultado multimédia novo é afirmado.

## Regressão completa na árvore da Fase III (`828f325`, Python 3.12, com openpyxl/python-docx/python-pptx/ezdxf/opencv)
Ver `evidence/regress_phase3_828f325_SUMMARY.txt`: Unified 612 testes OK (4 ignorados, antes 8 — oráculos Office/ezdxf agora executam), bench_* OK, smoke de clone OK, pytest OK, noturno 9 OK.
Bloqueados por ambiente (não por código): `ops/treino_factual` (precisa de `torch`; o proxy recusou o host de download), `tools/selector_test` (precisa de servidor vivo). `ops_test_stair_engine_cp`, `ops/regressao`, `deploy/porteiro`: 0 testes unittest (rc=5, sem testes descobríveis — não é falha).
