# Requisitos de hardware

Estado: **sem medições**. O pedido exige requisitos baseados em benchmarks, e nenhum benchmark foi autorizado nem executado nesta fase. Este documento não contém números de VRAM.

## O que existe

| Dado | Onde | Grau |
|---|---|---|
| Tamanho em disco dos 9 modelos instalados | `models/manifest.json` (bytes e digest observados no Acer) | medido (disco), não VRAM |
| Contagem de parâmetros e dtype dos candidatos | `catalog/technologies.json` → `hardware`, a partir de `evidence/hf_model_stats_2026-12-04.json` | metadados do registo. **Tamanho dos pesos, não VRAM** |
| Hardware do Acer | não inventariado neste ramo | — |

## Porque não há estimativas

A VRAM depende de vários fatores:

- quantização;
- contexto;
- tamanho do lote;
- motor de inferência (Ollama, vLLM);
- cache KV.

Valores de memória ou de fichas de fornecedores seriam inventados ou desatualizados. As fichas dos fornecedores não foram recolhidas de forma sistemática. Onde existirem, entram no catálogo com o grau `vendor_stated` e a fonte.

## Como serão obtidos

Ver `BENCHMARK_PLAN.md`. O resultado de cada execução regista:

- `catalog_id`;
- digest;
- quantização;
- dispositivo (modelo e VRAM total);
- pico de VRAM;
- contexto;
- débito;
- latência.

O `measured_vram_mb` do Model Registry é preenchido só a partir desses registos.

## Plano por patamar de GPU (Fase IV) — cálculo, não medição

Só pesos, em GB: parâmetros (mil milhões) × bytes por parâmetro (BF16 = 2; Q8 ≈ 1; Q4_K_M ≈ 0,6). A cache KV e a ativação somam-se por pedido e dependem do contexto e da concorrência: são medidas no primeiro ensaio, não estimadas aqui. Contagens de parâmetros lidas em 2026-12-04 da API do Hugging Face (`safetensors.total`): granite-3.3-8b 8,17 B; qwen3-vl-4b 4,44 B; qwen3-embedding/reranker-0.6b 0,60 B cada; qwen2.5-coder-7b 7,62 B; qwen3-embedding-8b 7,57 B; olmocr-2-7b 8,29 B; qwen3-reranker-8b 8,19 B. Só entram modelos do catálogo com licença declarada permissiva (todos `COMMERCIAL_CONDITIONAL`, logo sem uso comercial até aprovação documental).

| Patamar | Conjunto residente proposto (BF16) | Pesos | Margem para KV/concorrência |
|---|---|---|---|
| 48 GB | Intelligence: granite-3.3-8b (16) · Vision: qwen3-vl-4b (≈9) · Knowledge: qwen3-embedding-0.6b + qwen3-reranker-0.6b (≈2,4) | ≈27 | ≈21 GB |
| 96 GB | 48 GB + Code: qwen2.5-coder-7b (≈15) + Knowledge 8B: qwen3-embedding-8b (≈16) | ≈58 | ≈38 GB |
| 141 GB | 96 GB + documentos: olmocr-2-7b (≈16) + qwen3-reranker-8b (≈16) | ≈90 | ≈51 GB |
| 288 GB | 141 GB em 2 réplicas para concorrência, ou um modelo de chat maior **depois** de entrar no catálogo com revisão de licença | — | — |

Engineering não é um modelo: são os motores determinísticos (betão, cerâmica, medições, orçamento), que correm em CPU.

Primeiro ensaio em cada patamar (quando existir acesso; nenhum serviço pago foi contratado): tokens/s de prefill e decode, p50/p95 a 1, 4 e 16 pedidos, VRAM máxima medida (`nvidia-smi`), com o mesmo conjunto de prompts para todos. Resultados vão para `registry_data/models.json` (`metrics.measured` + `evidence`); o registo recusa métricas sem ficheiro de evidência.

**Ensaio em CPU neste contentor: bloqueado.** O runtime existe no PyPI (só código-fonte, sem wheel), mas os pesos GGUF são servidos por `us.aws.cdn.hf.co`, que a política de rede do ambiente recusa (proxy 403). Não alterei a configuração do ambiente. Desbloqueio: autorizar esse host, ou colocar o ficheiro GGUF no contentor.
