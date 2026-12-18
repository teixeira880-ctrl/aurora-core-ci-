# Teste Wan2.2 — 12/12/2026 (H100, Ollama a correr ao lado)

| Modelo | Tempo | Pico VRAM | Saída |
|---|---|---|---|
| TI2V-5B (produção) | 315 s | 25,6 GB | 1280x704, 121 frames, 24 fps, 50 passos |
| T2V-A14B (/scratch) | 2314 s | 37,4 GB | 1280x720, 81 frames, 16 fps, 40 passos, cpu_offload |

Qualidade: o A14B segue melhor o pedido (o cão come sozinho do prato); o 5B pôs uma mão a dar-lhe a comida.
O A14B demora 7x mais com cpu_offload; sem offload (cabe em 80 GB só com o Ollama parado) seria bem mais rápido.
