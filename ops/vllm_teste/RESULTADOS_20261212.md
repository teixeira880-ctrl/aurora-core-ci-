# vLLM vs Ollama — Qwen3-4B Instruct, H100, 12/12/2026 (produção a correr ao lado; vLLM com 25 % da GPU, desligado no fim)
| Motor | 1 pedido | 16 em paralelo | latência mediana (16) |
|---|---|---|---|
| Ollama (q4_K_M) | 225 tok/s | 226 tok/s | 9,6 s |
| vLLM 0.35 (bf16) | 162 tok/s | **2336 tok/s** | **1,7 s** |
Conclusão: com vários utilizadores (ConstruPilot), o vLLM dá ~10x o débito e mantém a latência; com 1 utilizador o Ollama é um pouco mais rápido.
Próximo passo (por decidir): servir o modelo rápido da Aurora pelo vLLM (com o modelo afinado em formato HF) e manter o Ollama como reserva.
