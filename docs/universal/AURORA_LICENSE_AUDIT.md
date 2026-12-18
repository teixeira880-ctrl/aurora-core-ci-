# Auditoria de licenças (este ramo)

| Componente | Licença | Uso | Notas |
|---|---|---|---|
| Granite 3.3 2B Instruct (GGUF) | Apache-2.0 (só no cartão) | Testes reais (dev) | sha256 em `AURORA_MODEL_REGISTRY.json` |
| Qwen3-4B (GGUF) | Apache-2.0 (LICENSE lido) | Testes reais (dev) | Não é a build de produção |
| llama-cpp-python 0.3.38 | MIT (metadado do pacote) | Só no adaptador de desenvolvimento | Nunca no produto |
| Playwright / Chromium | Apache-2.0 / BSD (pré-instalados no ambiente) | Só na verificação da interface | Nunca no produto |
| pytest | MIT | Só para correr `ops/test_stair_engine_cp.py` num venv de desenvolvimento | — |

| faster-whisper 1.1.1 | MIT (metadado) | Motor STT opcional do worker (`stt.py`); só no contentor de desenvolvimento | Instalar no worker do Acer exige autorização |
| ctranslate2 4.9.2 | MIT (metadado) | Runtime do STT | — |
| PyAV (av) 19.0.2 | BSD-3-Clause (metadado) | Importado pelo faster-whisper; o `stt.py` não o usa para descodificar | **Decisão pendente**, ver abaixo |
| Systran/faster-whisper-small @536b0662 | MIT (etiqueta do cartão) | Pesos STT; `model.bin` sha256 3e305921…d671 | — |
| google/fleurs @70bb2e84 (pt_br dev) | CC-BY-4.0 (etiqueta) | Só avaliação; não é distribuído | Atribuição na evidência |
| jiwer 4.0.0 | Apache-2.0 | Instalado no venv de avaliação, não usado (WER próprio) | — |

**PyAV / FFmpeg (decisão do proprietário).**
- Leitura feita: as bibliotecas FFmpeg da wheel declaram "LGPL version 3 or later" (texto embutido em `libavcodec`/`libavformat`).
- A configuração embutida mostra `--enable-version3`, mas sem `--enable-gpl`.
- A pasta `av.libs` inclui, mesmo assim, `libx264` e `libx265`.
- O SBOM da wheel (`sboms/auditwheel.cdx.json`) só lista pacotes RPM do sistema (libXau, libdrm, libxcb), sem campos de licença.
- A pasta `licenses/` só tem a licença BSD do PyAV.
- **A licença de x264/x265 não está documentada na wheel.** Tem de ser confirmada nos projetos de origem antes de qualquer distribuição.
- **Consequência:** até essa confirmação, a wheel não entra no pacote distribuído.
- **Alternativas a avaliar:**
  - uma build de FFmpeg só LGPL;
  - usar o CTranslate2 diretamente, sem faster-whisper/PyAV;
  - manter o STT fora do pacote distribuído.

**Dependências de produção:** até agora, **nenhuma nova obrigatória**.
- O `conversations.py` e o `accounts.py` usam stdlib e o FastAPI já existente.
- O STT é opcional: sem o pacote e o modelo, o worker responde que o motor está indisponível.
O catálogo completo e o portão de licenças estão no PR #1, sem cópia para aqui.

| BAAI/bge-m3 (ONNX oficial, revisão 5617a9f6) | MIT pela etiqueta do cartão; **o repositório não tem ficheiro LICENSE na raiz** (404 a 2026-12-09) | Pesos do modelo de embeddings, para a recuperação de memória por embeddings (ligada no worker, desligada por defeito; instalar no Acer exige autorização) | Hashes conferidas com a API: model.onnx f8425123…, model.onnx_data 1eebfb28… |
| onnxruntime 1.32.0 | MIT (metadados do pacote) | Runtime ONNX em CPU do embedder da memória; dependência só quando `AUA_MEMORY_EMBED_DIR` está definido | Lido dos metadados instalados, não do texto da licença |
| tokenizers 0.23.3 | Apache-2.0 (classificador do pacote) | Tokenizador do bge-m3 | Idem |
| numpy 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 (License-Expression) | Vetores do embedder | Idem |
| wasmtime 51.0.0 (wheel PyPI) | Apache-2.0 WITH LLVM-exception (License-Expression e ficheiro `licenses/LICENSE` do pacote) | Runtime do sandbox de código WASI (`ops/sandbox_wasi`), opcional; só com `AUA_CODE_SANDBOX` | Lido dos metadados instalados; não está commitado: é instalado em `.runtime` (ignorado pelo git) |
| CPython 3.12.0 para WASI (`python.wasm`, VMware Labs webassembly-language-runtimes, release `python/3.12.0+20231211-040d5a6`) | CPython: PSF-2.0. Os scripts de build do repositório da VMware Labs são Apache-2.0 **(não verificado a partir daqui: a transferência no GitHub devolveu 403)** | Interpretador convidado do sandbox WASI | sha256 e5dc5a39…a7763 fixo e verificado em cada arranque; o binário não é commitado. **Antes de distribuir, confirmar o texto da licença na página da release.** |
