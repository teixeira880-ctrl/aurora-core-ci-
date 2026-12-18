# Modelo de segurança para tecnologias externas

Estado: **desenho**. Regra do pedido: não executar código externo sem avaliação de segurança.

## 1. Ameaças específicas de modelos e bibliotecas abertas

| Ameaça | Exemplo | Controlo |
|---|---|---|
| Execução de código ao carregar pesos | ficheiros pickle (`.bin`, `.pt`, `.ckpt`) | aceitar só `safetensors`/GGUF. Rejeitar `trust_remote_code=True` salvo revisão linha a linha do código remoto no commit fixado |
| Repositório alterado depois da avaliação | revisão HF ou tag Git móvel | fixar por commit/sha (o catálogo já regista `revision`) e verificar o digest à instalação |
| Dependência maliciosa ou comprometida | pacote PyPI com nome parecido | versões fixadas, `pip install --require-hashes` no laboratório, SBOM comparado com o catálogo (gate) |
| Exfiltração | biblioteca de agentes ou navegador com rede | laboratório sem segredos; saída de rede restrita; agentes e navegação continuam desativados externamente (`registry.py`: `agents`, `sandbox`, `search.web` UNAVAILABLE por política) |
| Injeção através de documentos | instruções num PDF processado por um VLM | os valores extraídos passam por `grounded()` (`orchestrator.py:29`); o LLM não tem ferramentas com efeitos |
| Binários nativos | wheels com bibliotecas embutidas | inventário no SBOM; licença e origem verificadas |

## 2. Admissão ao laboratório (checklist por tecnologia)

1. Entrada no catálogo com licença diferente de `BLOCKED`/`RESEARCH_ONLY`.
2. Commit ou sha fixado, mais o digest.
3. Formato de pesos seguro e sem código remoto, ou revisão escrita do código remoto.
4. Avisos de segurança conhecidos (GitHub Security Advisories, OSV) consultados e registados com a data. **Nesta fase não foi feita nenhuma consulta.**
5. Execução apenas no ambiente do laboratório, sem chaves nem dados de clientes.

## 3. Resultados do varrimento desta fase

O varrimento foi feito só sobre metadados: `tools/card_sweep.py`, com resultado em `evidence/card_sweep_2026-12-04.json`.

**Modelos inspecionados:** 80 modelos `COMMERCIAL_CONDITIONAL`, na revisão fixada.

**13 declaram `auto_map`**, ou seja, precisam de código do repositório para carregar:

- `deepseek-ocr`, `deepseek-ocr-2`, `dots.ocr`, `florence-2-large`;
- `mistral-multimodal-embed-1b`, `paddleocr-vl-1.8`, `unlimited-ocr-2`;
- `aion-1.0-instruct-2.3b`, `internvl3_5-8b`, `kimi-linear-48b-a3b-instruct`;
- `molmo3-8b`, `phi-4-mini-instruct`, `step-3.7-flash`.

Ficam condicionados a revisão do código.

**Os modelos noutros estados não foram inspecionados.**

**13 repositórios sem índice safetensors** no Hub precisam de verificação do formato dos pesos antes de qualquer carga (pickle é recusado):

- `bge-m3`, `colpali-v1.3`, `colqwen2-v1.0`, `colqwen2.5-v0.2`;
- `depth-anything-v2-large`, `docling-models`, `hunyuan3d-2.1`, `mistral-large-4-1t-a52b`;
- `moge-2-vitl-normal`, `moge-3-vitl`, `pp-ocrv5_server_rec`, `sam3.1`, `trellis.2-4b`.

**Avisos de segurança (OSV/GHSA):** não foram consultados.

## 4. O que se mantém

Nada nesta fase altera controlos existentes:

- chaves e scopes (`aua_defs.py:8-9`);
- política SSRF;
- Guardian;
- quotas de ficheiros.
