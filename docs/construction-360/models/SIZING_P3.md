# Candidatos a modelos self-hosted (Fase III): licenças, versões e dimensionamento de VRAM

**Estimativas calculadas**, não medições. Fonte: API do Hugging Face com revisão fixada (sha). Os pesos são os bytes dos ficheiros `*.safetensors` da raiz.
**Não foi descarregado nenhum peso, não foi usada nenhuma GPU e nenhum modelo foi avaliado nesta tabela.**
A KV cache (bf16) foi calculada a partir de `config.json`. Fica **excluído**: ativações, espaço de trabalho do runtime, fragmentação e overheads de paralelismo.
Por isso, "cabe" não é afirmado. Mostra-se a folga máxima. Capacidades de raciocínio, ferramentas e código = alegação do editor, **não avaliada aqui**.

**Seleção dos 15:**
1. Listagem da API do HF, os 60 mais descarregados por combinação licença (apache-2.0 / mit) × tarefa (text-generation / image-text-to-text), em `collect/listing_2026-12-04.json`.
2. Só editores originais, por lista explícita de organizações em `fetch_meta.py`. Excluídos derivados de terceiros e quantizações (GGUF, AWQ, GPTQ, FP8, ...). As variantes NVFP4 da listagem (por exemplo `nvidia/Qwen3.6-35B-A3B-NVFP4` e `nvidia/Gemma-4-26B-A4B-NVFP4`, em `collect/listing_2026-12-04.json`) foram excluídas **à mão** pelo executor, não por um filtro, e **não foram avaliadas** (licença, revisão e qualidade). Por isso, em 24/48 GB não aparece nenhum candidato de visão ou de código em bf16; essas variantes ficam por avaliar.
3. Escolha manual pelo executor: as versões mais recentes de cada família em vários escalões de tamanho, mais 2 modelos de OCR para documentos. **Não é uma seleção exaustiva nem uma classificação de qualidade.**
Scripts: `collect/fetch_meta.py` (metadados e configuração) e `collect/licence_files.py` (licença completa, sha256 bruto e normalizado, marcador do texto-padrão: Apache "END OF TERMS AND CONDITIONS" e MIT "THE SOFTWARE IS PROVIDED AS IS"). Os textos com o mesmo hash normalizado são iguais.

| Modelo | Revisão | Licença (ficheiro completo lido na revisão) | Parâmetros (safetensors) | Pesos publicados (GB) | KV 32k / 128k, 1 sequência (GB) | Papel provável |
|---|---|---|---|---|---|---|
| `Qwen/Qwen3.8-27B` | `37561816e66b` | apache-2.0; ficheiro completo sha256 `bbedc3fda3…` (normalizado `f843da8c75…`), texto-padrão confirmado pelo marcador final | 27.8 B | 55.56 | 2.15 / 8.59 + estado constante de 48 linear layers | text reasoning, vision (image input) |
| `Qwen/Qwen3.6-27B` | `1cda14dd71a3` | apache-2.0; ficheiro completo sha256 `50cbab8a89…` (normalizado `f843da8c75…`), texto-padrão confirmado pelo marcador final | 27.8 B | 55.56 | 2.15 / 8.59 + estado constante de 48 linear layers | text reasoning, vision (image input) |
| `Qwen/Qwen3.6-35B-A3B` | `345d467b117d` | apache-2.0; ficheiro completo sha256 `50cbab8a89…` (normalizado `f843da8c75…`), texto-padrão confirmado pelo marcador final | 36.0 B | 71.90 | 0.67 / 2.68 + estado constante de 30 linear layers | text reasoning, vision (image input) |
| `Qwen/Qwen3-Coder-30B-A3B-Instruct` | `b2cff646eb4b` | apache-2.0; ficheiro completo sha256 `832dd9e00a…` (normalizado `fcd318ea28…`), texto-padrão confirmado pelo marcador final | 30.5 B | 61.07 | 3.22 / 12.88 | text reasoning, coding |
| `google/gemma-4-31B-it` | `842da3794eaa` | apache-2.0 (só etiqueta: **sem ficheiro LICENSE na revisão**, verificar antes de aprovar) | 31.3 B | 62.55 | 3.52 / 11.58 | text reasoning, vision (image input) |
| `google/gemma-4-26B-A4B-it` | `4d7ae4984b7d` | apache-2.0 (só etiqueta: **sem ficheiro LICENSE na revisão**, verificar antes de aprovar) | 25.8 B | 51.61 | 0.88 / 2.89 | text reasoning, vision (image input) |
| `openai/gpt-oss-20b` | `6cee5e81ee83` | apache-2.0; ficheiro completo sha256 `58d1e17ffe…` (normalizado `283ea6cc29…`), texto-padrão confirmado pelo marcador final | 20.9 B | 13.76 | 0.81 / 3.22 | text reasoning |
| `openai/gpt-oss-120b` | `b5c939de8f75` | apache-2.0; ficheiro completo sha256 `58d1e17ffe…` (normalizado `283ea6cc29…`), texto-padrão confirmado pelo marcador final | 116.8 B | 65.25 | 1.21 / 4.84 | text reasoning |
| `zai-org/GLM-5.3-Flash` | `46a050bec130` | mit; ficheiro completo sha256 `30b85b6b96…` (normalizado `09434d7b63…`), texto-padrão confirmado pelo marcador final | 321.3 B | 328.34 | não estimada (atenção comprimida/esparsa ou específica: fórmula padrão não aplicável) | text reasoning, vision (image input) |
| `zai-org/GLM-5.2` | `cf457fa734ab` | mit; ficheiro completo sha256 `f4a18c6ae4…` (normalizado `5b37e02dde…`), texto-padrão confirmado pelo marcador final | 753.3 B | 1506.67 | não estimada (atenção comprimida/esparsa ou específica: fórmula padrão não aplicável) | text reasoning |
| `deepseek-ai/DeepSeek-V4-Flash` | `60d8d70770c6` | mit; ficheiro completo sha256 `f2c6c60281…` (normalizado `1c8f573e83…`), texto-padrão confirmado pelo marcador final | 290.9 B | 159.62 | não estimada (atenção comprimida/esparsa ou específica: fórmula padrão não aplicável) | text reasoning |
| `deepseek-ai/DeepSeek-V4.1-Flash` | `314113f8a7da` | mit; ficheiro completo sha256 `f2c6c60281…` (normalizado `1c8f573e83…`), texto-padrão confirmado pelo marcador final | 763.2 B | 510.30 | não estimada (atenção comprimida/esparsa ou específica: fórmula padrão não aplicável) | text reasoning, vision (image input) |
| `deepseek-ai/DeepSeek-V4-Pro` | `b5968e9190ef` | mit; ficheiro completo sha256 `f2c6c60281…` (normalizado `1c8f573e83…`), texto-padrão confirmado pelo marcador final | 1598.8 B | 864.72 | não estimada (atenção comprimida/esparsa ou específica: fórmula padrão não aplicável) | text reasoning |
| `deepseek-ai/DeepSeek-OCR` | `9f30c71f441d` | mit; ficheiro completo sha256 `f2c6c60281…` (normalizado `1c8f573e83…`), texto-padrão confirmado pelo marcador final | 3.3 B | 6.67 | não estimada (atenção comprimida/esparsa ou específica: fórmula padrão não aplicável) | document OCR (plans, datasheets) |
| `baidu/Unlimited-OCR-2` | `cb16b920ec22` | mit (só etiqueta: **sem ficheiro LICENSE na revisão**, verificar antes de aprovar) | 3.3 B | 6.69 | não estimada (atenção comprimida/esparsa ou específica: fórmula padrão não aplicável) | document OCR (plans, datasheets) |

## Só pesos: folga por perfil de VRAM (GB por GPU × n.º de GPUs)

Mostra a capacidade total menos os pesos publicados. Negativo = os pesos não cabem, nem antes de KV e runtime. Multi-GPU assume divisão perfeita (tensor ou pipeline parallel), o que é otimista.

| Modelo | 24×1 | 24×2 | 24×4 | 24×8 | 48×1 | 48×2 | 48×4 | 48×8 | 96×1 | 96×2 | 96×4 | 96×8 | 141×1 | 141×2 | 141×4 | 141×8 | 288×1 | 288×2 | 288×4 | 288×8 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `Qwen/Qwen3.8-27B` | ✗ | ✗ | 40 | 136 | ✗ | 40 | 136 | 328 | 40 | 136 | 328 | 712 | 85 | 226 | 508 | 1072 | 232 | 520 | 1096 | 2248 |
| `Qwen/Qwen3.6-27B` | ✗ | ✗ | 40 | 136 | ✗ | 40 | 136 | 328 | 40 | 136 | 328 | 712 | 85 | 226 | 508 | 1072 | 232 | 520 | 1096 | 2248 |
| `Qwen/Qwen3.6-35B-A3B` | ✗ | ✗ | 24 | 120 | ✗ | 24 | 120 | 312 | 24 | 120 | 312 | 696 | 69 | 210 | 492 | 1056 | 216 | 504 | 1080 | 2232 |
| `Qwen/Qwen3-Coder-30B-A3B-Instruct` | ✗ | ✗ | 35 | 131 | ✗ | 35 | 131 | 323 | 35 | 131 | 323 | 707 | 80 | 221 | 503 | 1067 | 227 | 515 | 1091 | 2243 |
| `google/gemma-4-31B-it` | ✗ | ✗ | 33 | 129 | ✗ | 33 | 129 | 321 | 33 | 129 | 321 | 705 | 78 | 219 | 501 | 1065 | 225 | 513 | 1089 | 2241 |
| `google/gemma-4-26B-A4B-it` | ✗ | ✗ | 44 | 140 | ✗ | 44 | 140 | 332 | 44 | 140 | 332 | 716 | 89 | 230 | 512 | 1076 | 236 | 524 | 1100 | 2252 |
| `openai/gpt-oss-20b` | 10 | 34 | 82 | 178 | 34 | 82 | 178 | 370 | 82 | 178 | 370 | 754 | 127 | 268 | 550 | 1114 | 274 | 562 | 1138 | 2290 |
| `openai/gpt-oss-120b` | ✗ | ✗ | 31 | 127 | ✗ | 31 | 127 | 319 | 31 | 127 | 319 | 703 | 76 | 217 | 499 | 1063 | 223 | 511 | 1087 | 2239 |
| `zai-org/GLM-5.3-Flash` | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | 56 | ✗ | ✗ | 56 | 440 | ✗ | ✗ | 236 | 800 | ✗ | 248 | 824 | 1976 |
| `zai-org/GLM-5.2` | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | 797 |
| `deepseek-ai/DeepSeek-V4-Flash` | ✗ | ✗ | ✗ | 32 | ✗ | ✗ | 32 | 224 | ✗ | 32 | 224 | 608 | ✗ | 122 | 404 | 968 | 128 | 416 | 992 | 2144 |
| `deepseek-ai/DeepSeek-V4.1-Flash` | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | 258 | ✗ | ✗ | 54 | 618 | ✗ | 66 | 642 | 1794 |
| `deepseek-ai/DeepSeek-V4-Pro` | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | ✗ | 263 | ✗ | ✗ | 287 | 1439 |
| `deepseek-ai/DeepSeek-OCR` | 17 | 41 | 89 | 185 | 41 | 89 | 185 | 377 | 89 | 185 | 377 | 761 | 134 | 275 | 557 | 1121 | 281 | 569 | 1145 | 2297 |
| `baidu/Unlimited-OCR-2` | 17 | 41 | 89 | 185 | 41 | 89 | 185 | 377 | 89 | 185 | 377 | 761 | 134 | 275 | 557 | 1121 | 281 | 569 | 1145 | 2297 |

## Leitura (só pesos: os pesos cabem **antes** de KV e runtime; não é uma afirmação de que o modelo corre)
- **24 GB:** os pesos cabem para os 2 modelos de OCR (6,7 GB) e para o `gpt-oss-20b` (13,76 GB publicados; os `safetensors` têm partes em U8 empacotado). Os 27–35 B em bf16 precisam de uma versão quantizada, que é outro artefacto, com outra licença e revisão a verificar e qualidade não avaliada.
- **48 GB:** os pesos cabem para o `gpt-oss-20b`. Os 27–31 B em bf16 (51–63 GB) não cabem.
- **96 GB:** os pesos cabem para o Qwen3.6/3.8-27B, o Qwen3.6-35B-A3B, o Qwen3-Coder-30B, o Gemma 4 (31B e 26B-A4B) e o `gpt-oss-120b` (65 GB).
- **141 GB:** mais folga para contexto longo e várias sequências. Os pesos do DeepSeek-V4-Flash (160 GB) só cabem a partir de 2 GPUs.
- **288 GB / multi-GPU:** os pesos cabem para o GLM-5.3-Flash (328 GB) a partir de 2×288 ou 4×96; para o DeepSeek-V4.1-Flash (510 GB) a partir de 4×141 ou 2×288; para o V4-Pro (865 GB) a partir de 8×141 ou 4×288; para o GLM-5.2 (1,5 TB em bf16) só em 8×288 (ou multi-nó).
- **Nenhuma GPU foi contratada.** A escolha final exige: aprovação de licença por item, avaliação no benchmark de construção (`docs/construction-360/model_eval/cases.v2.json`) e autorização de custos.
- **Runtimes de serving** (por exemplo vLLM, SGLang, TensorRT-LLM, llama.cpp) são **novos itens de licença**: não foram avaliados nem aprovados, e cada um entra no manifesto antes de ser usado.
- **Camadas de atenção linear (Qwen3.6 e Qwen3.8):** o `need_gb` destes modelos inclui só a KV das camadas de atenção completa. O estado por sequência das camadas lineares **não foi estimado** e acresce a esse valor.

Gerado por `make_sizing_p3.py`, sem rede, a partir de `candidates_p3.raw.json`.

**Reprodutibilidade de `candidates_p3.raw.json`:** a listagem e os metadados vêm de `collect/listing_2026-12-04.json` e `collect/fetch_meta.py`, e os textos de licença de `collect/licence_files.py`. Três passos foram executados **em linha** (não estão num script versionado): a soma dos bytes dos ficheiros `.safetensors` da raiz de cada repositório (`weights_bytes`), a derivação do `attention` a partir do `config.json` (`layer_types`, `num_key_value_heads`, `head_dim`, `sliding_window`) e a classificação `compressed` para as arquiteturas MLA/comprimidas. Os valores podem ser reverificados contra a API na revisão `sha` fixada.

## Configurações por perfil (contexto 32768, 4 sequências; primeiro os candidatos com KV estimada e, entre eles, o maior com folga ≥ 0 antes de runtime; **heurística de tamanho e não de qualidade**)

| Perfil | Raciocínio (texto) | Visão | Código | OCR | Texto maior: só pesos, KV não estimada |
|---|---|---|---|---|---|
| 24 GB × 1 | `gpt-oss-20b` (precisa 17.00 GB; folga 7.00) | — | — | `Unlimited-OCR-2` (precisa 6.69+KV? GB; folga ?) | — |
| 24 GB × 2 | `gpt-oss-20b` (precisa 17.00 GB; folga 31.00) | — | — | `Unlimited-OCR-2` (precisa 6.69+KV? GB; folga ?) | — |
| 24 GB × 4 | `gpt-oss-120b` (precisa 70.10 GB; folga 25.90) | `Qwen3.6-35B-A3B` (precisa 74.59 GB; folga 21.41) | `Qwen3-Coder-30B-A3B-Instruct` (precisa 73.95 GB; folga 22.05) | `Unlimited-OCR-2` (precisa 6.69+KV? GB; folga ?) | — |
| 24 GB × 8 | `gpt-oss-120b` (precisa 70.10 GB; folga 121.90) | `Qwen3.6-35B-A3B` (precisa 74.59 GB; folga 117.41) | `Qwen3-Coder-30B-A3B-Instruct` (precisa 73.95 GB; folga 118.05) | `Unlimited-OCR-2` (precisa 6.69+KV? GB; folga ?) | `DeepSeek-V4-Flash` (pesos 159.62 GB; folga só de pesos 32.38) |
| 48 GB × 1 | `gpt-oss-20b` (precisa 17.00 GB; folga 31.00) | — | — | `Unlimited-OCR-2` (precisa 6.69+KV? GB; folga ?) | — |
| 48 GB × 2 | `gpt-oss-120b` (precisa 70.10 GB; folga 25.90) | `Qwen3.6-35B-A3B` (precisa 74.59 GB; folga 21.41) | `Qwen3-Coder-30B-A3B-Instruct` (precisa 73.95 GB; folga 22.05) | `Unlimited-OCR-2` (precisa 6.69+KV? GB; folga ?) | — |
| 48 GB × 4 | `gpt-oss-120b` (precisa 70.10 GB; folga 121.90) | `Qwen3.6-35B-A3B` (precisa 74.59 GB; folga 117.41) | `Qwen3-Coder-30B-A3B-Instruct` (precisa 73.95 GB; folga 118.05) | `Unlimited-OCR-2` (precisa 6.69+KV? GB; folga ?) | `DeepSeek-V4-Flash` (pesos 159.62 GB; folga só de pesos 32.38) |
| 48 GB × 8 | `gpt-oss-120b` (precisa 70.10 GB; folga 313.90) | `Qwen3.6-35B-A3B` (precisa 74.59 GB; folga 309.41) | `Qwen3-Coder-30B-A3B-Instruct` (precisa 73.95 GB; folga 310.05) | `Unlimited-OCR-2` (precisa 6.69+KV? GB; folga ?) | `GLM-5.3-Flash` (pesos 328.34 GB; folga só de pesos 55.66) |
| 96 GB × 1 | `gpt-oss-120b` (precisa 70.10 GB; folga 25.90) | `Qwen3.6-35B-A3B` (precisa 74.59 GB; folga 21.41) | `Qwen3-Coder-30B-A3B-Instruct` (precisa 73.95 GB; folga 22.05) | `Unlimited-OCR-2` (precisa 6.69+KV? GB; folga ?) | — |
| 96 GB × 2 | `gpt-oss-120b` (precisa 70.10 GB; folga 121.90) | `Qwen3.6-35B-A3B` (precisa 74.59 GB; folga 117.41) | `Qwen3-Coder-30B-A3B-Instruct` (precisa 73.95 GB; folga 118.05) | `Unlimited-OCR-2` (precisa 6.69+KV? GB; folga ?) | `DeepSeek-V4-Flash` (pesos 159.62 GB; folga só de pesos 32.38) |
| 96 GB × 4 | `gpt-oss-120b` (precisa 70.10 GB; folga 313.90) | `Qwen3.6-35B-A3B` (precisa 74.59 GB; folga 309.41) | `Qwen3-Coder-30B-A3B-Instruct` (precisa 73.95 GB; folga 310.05) | `Unlimited-OCR-2` (precisa 6.69+KV? GB; folga ?) | `GLM-5.3-Flash` (pesos 328.34 GB; folga só de pesos 55.66) |
| 96 GB × 8 | `gpt-oss-120b` (precisa 70.10 GB; folga 697.90) | `Qwen3.6-35B-A3B` (precisa 74.59 GB; folga 693.41) | `Qwen3-Coder-30B-A3B-Instruct` (precisa 73.95 GB; folga 694.05) | `Unlimited-OCR-2` (precisa 6.69+KV? GB; folga ?) | `DeepSeek-V4.1-Flash` (pesos 510.30 GB; folga só de pesos 257.70) |
| 141 GB × 1 | `gpt-oss-120b` (precisa 70.10 GB; folga 70.90) | `Qwen3.6-35B-A3B` (precisa 74.59 GB; folga 66.41) | `Qwen3-Coder-30B-A3B-Instruct` (precisa 73.95 GB; folga 67.05) | `Unlimited-OCR-2` (precisa 6.69+KV? GB; folga ?) | — |
| 141 GB × 2 | `gpt-oss-120b` (precisa 70.10 GB; folga 211.90) | `Qwen3.6-35B-A3B` (precisa 74.59 GB; folga 207.41) | `Qwen3-Coder-30B-A3B-Instruct` (precisa 73.95 GB; folga 208.05) | `Unlimited-OCR-2` (precisa 6.69+KV? GB; folga ?) | `DeepSeek-V4-Flash` (pesos 159.62 GB; folga só de pesos 122.38) |
| 141 GB × 4 | `gpt-oss-120b` (precisa 70.10 GB; folga 493.90) | `Qwen3.6-35B-A3B` (precisa 74.59 GB; folga 489.41) | `Qwen3-Coder-30B-A3B-Instruct` (precisa 73.95 GB; folga 490.05) | `Unlimited-OCR-2` (precisa 6.69+KV? GB; folga ?) | `DeepSeek-V4.1-Flash` (pesos 510.30 GB; folga só de pesos 53.70) |
| 141 GB × 8 | `gpt-oss-120b` (precisa 70.10 GB; folga 1057.90) | `Qwen3.6-35B-A3B` (precisa 74.59 GB; folga 1053.41) | `Qwen3-Coder-30B-A3B-Instruct` (precisa 73.95 GB; folga 1054.05) | `Unlimited-OCR-2` (precisa 6.69+KV? GB; folga ?) | `DeepSeek-V4-Pro` (pesos 864.72 GB; folga só de pesos 263.28) |
| 288 GB × 1 | `gpt-oss-120b` (precisa 70.10 GB; folga 217.90) | `Qwen3.6-35B-A3B` (precisa 74.59 GB; folga 213.41) | `Qwen3-Coder-30B-A3B-Instruct` (precisa 73.95 GB; folga 214.05) | `Unlimited-OCR-2` (precisa 6.69+KV? GB; folga ?) | `DeepSeek-V4-Flash` (pesos 159.62 GB; folga só de pesos 128.38) |
| 288 GB × 2 | `gpt-oss-120b` (precisa 70.10 GB; folga 505.90) | `Qwen3.6-35B-A3B` (precisa 74.59 GB; folga 501.41) | `Qwen3-Coder-30B-A3B-Instruct` (precisa 73.95 GB; folga 502.05) | `Unlimited-OCR-2` (precisa 6.69+KV? GB; folga ?) | `DeepSeek-V4.1-Flash` (pesos 510.30 GB; folga só de pesos 65.70) |
| 288 GB × 4 | `gpt-oss-120b` (precisa 70.10 GB; folga 1081.90) | `Qwen3.6-35B-A3B` (precisa 74.59 GB; folga 1077.41) | `Qwen3-Coder-30B-A3B-Instruct` (precisa 73.95 GB; folga 1078.05) | `Unlimited-OCR-2` (precisa 6.69+KV? GB; folga ?) | `DeepSeek-V4-Pro` (pesos 864.72 GB; folga só de pesos 287.28) |
| 288 GB × 8 | `gpt-oss-120b` (precisa 70.10 GB; folga 2233.90) | `Qwen3.6-35B-A3B` (precisa 74.59 GB; folga 2229.41) | `Qwen3-Coder-30B-A3B-Instruct` (precisa 73.95 GB; folga 2230.05) | `Unlimited-OCR-2` (precisa 6.69+KV? GB; folga ?) | `DeepSeek-V4-Pro` (pesos 864.72 GB; folga só de pesos 1439.28) |

Detalhe em `CONFIGS_P3.json`. `fits` = `not_claimed` em todas as linhas: nenhum overhead de runtime foi declarado, e o overhead depende do runtime e da configuração escolhidos.
