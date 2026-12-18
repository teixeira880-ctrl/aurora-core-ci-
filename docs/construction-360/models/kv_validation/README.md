# Validação da fórmula de KV com medição real (Fase IV, §5)

**Medição real:**
- llama-cpp-python 0.3.38 em CPU, a carregar `Qwen3-4B-Q4_K_M.gguf`;
- metadados do modelo: 36 camadas, 8 cabeças KV, head_dim 128;
- configuração: KV em f16, n_batch e n_ubatch = 512, 1 sequência.

Os registos estão em `qwen3_4b_ctx*.log`.

| n_ctx | KV medido (llama.cpp) | `model_sizing.kv_bytes()` | Buffer de computação medido (ativações e workspace) |
|---|---|---|---|
| 2048 | 288,00 MiB | 288,0 MiB | 329,77 MiB |
| 8192 | 1152,00 MiB | 1152,0 MiB | 573,02 MiB |
| 32768 | 4608,00 MiB | 4608,0 MiB | 2157,02 MiB |

**Conclusões:**
- A fórmula de KV (atenção completa) coincide **exatamente** com o llama.cpp nos 3 contextos.
- **O buffer de computação não é desprezável e cresce com o contexto**: a 32k é 47 % do KV. Confirma que `model_sizing` não pode afirmar que um modelo cabe sem um `runtime_overhead_bytes` declarado.

**Limites:**
- **Validado apenas para atenção completa e para o llama.cpp em CPU.** Ficam por validar:
  - camadas sliding, linear e comprimidas;
  - KV em FP8;
  - vLLM em GPU (com outra gestão de memória, em blocos);
  - multi-GPU.
- Os buffers de computação do vLLM e da CUDA são outros. Medem-se com `gpu_bench/run_gpu_bench.sh` (preparado, não executado).
