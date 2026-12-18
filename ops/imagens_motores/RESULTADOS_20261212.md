# Motores de imagem — teste 12/12/2026 (H100, venv isolado, Ollama a correr)

| Teste | Z-Image-Turbo (produção) | Qwen-Image-2512 | FLUX.2 klein 4B |
|---|---|---|---|
| Cena de obra 1024² | 2,8 s · 23 GB · boa | 76 s (cpu_offload) · 41 GB · a mais detalhada | 0,8 s · 19 GB · boa |
| Cartaz com texto PT | 2,5 s · **texto 100 % certo** | 58 s · erros ("Orçiãmento gráis", "contspilot") | 0,8 s · erros ("grabis", "hurrs", "construpolit") |
| Edição de foto | — | — | 0,9 s · **excelente** (mantém cão/corrente/prato, troca a cozinha) |

Conclusão: Z-Image continua por omissão (também para texto). klein 4B entra para edição de fotos (/v1/images/edits).
Qwen-Image-2512 não compensa: 25x mais lento e pior no texto em PT. 54 GB em /scratch podem ser apagados (pedir confirmação).
