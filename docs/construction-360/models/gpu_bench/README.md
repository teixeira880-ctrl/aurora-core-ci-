# Benchmarks em GPU (Fase IV, §5): preparados, **não executados**
- Não há GPU no contentor de laboratório. Não foi contratado nenhum serviço pago: isso exige aprovação do fornecedor, do preço e do limite de utilização.
- **As flags do `vllm serve` e do `vllm bench serve` no script não foram verificadas na documentação da versão a usar.** Confirmar antes de executar.
- O `run_gpu_bench.sh` regista o ambiente, a cache KV reportada pelo vLLM, a memória por GPU a cada segundo e a latência/débito (concorrência 1/4/16; entradas de 512/4096/16384 tokens).
- **Objetivo:** confirmar, para cada candidato e perfil (24/48/96/141/288 GB, multi-GPU), as estimativas de `aurora_unified/model_sizing.py`, que só contam pesos e KV. A diferença medida é o custo de ativações, runtime e fragmentação, que hoje é uma entrada declarada.
- **FP8 na cache KV** (`kv_dtype=fp8`): só onde o hardware e a versão do vLLM o suportem, conforme a documentação primária do vLLM para essa versão. **NVFP4** só em GPUs com suporte nativo. Não se presume.
- Depois do servidor, correr os casos de utilização de ferramentas contra o mesmo endpoint. Isto precisa de um modo `--openai` no `run_tooluse.py`, ainda **não implementado** (o harness atual usa llama-cpp-python local).

## Estado do §5 nesta fase
- **Feito:** a fórmula de KV foi validada com medição real e o buffer de computação foi medido em CPU (`kv_validation/`).
- **Não feito:**
  - novos candidatos para Aurora Intelligence, Engineering, Vision, Knowledge, Code e Research, além dos 15 da Fase III;
  - contagens de bytes das variantes FP8 e NVFP4;
  - contabilidade de runtime e ativações em GPU.

  Estes pontos exigem a consulta dos repositórios de modelos e uma GPU aprovada.
