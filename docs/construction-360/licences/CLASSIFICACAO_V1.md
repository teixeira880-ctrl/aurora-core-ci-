# Classificação dos 13 componentes: indispensáveis à primeira versão funcional ou experimentais

**Nenhum componente foi aprovado.** Esta é uma classificação técnica feita para orientar a decisão do proprietário, um componente de cada vez. As aprovações continuam por preencher em `docs/aurora-omega/approvals/first_version_manifest.json` (`ae894b0`). **Isto não é parecer jurídico.**

Critério usado: um componente é **indispensável à v1** se o código de produção o importa ou o serve (gateway `aurora_unified/`, worker `aurora_unified/worker.py` que carrega módulos de `experimental/rc575` através de `AUA_RC_DIR`, e core `server/`), ou se uma dependência direta de `requirements.txt` o exige segundo os metadados do pacote instalado. Quando o uso depende de uma operação do worker, a classe é **condicional a essa operação estar na v1**. São indicadas todas as rotas que a alcançam. Essa decisão é do proprietário.

Evidência recolhida em 2026-12-04 no ramo `claude/construction-360`:
- **Importações:** `grep` completo das importações. Rotas em `aurora_unified/app.py:16-24`; operações do worker em `aurora_unified/worker.py:62-97`.
- **Dependências:** `importlib.metadata.requires()` em dois venvs (Python 3.13 e 3.12) com `httpx 0.29.0`, `httpcore 1.0.9`, `fastapi 0.165.0` e `pydantic 2.14.4`.
- **Correção:** uma primeira versão deste ficheiro classificava numpy, Pillow, pypdfium2, Qwen3-VL e Tesseract como "experimentais" porque o `grep` não considerou o worker. Estava errada.

| # | Componente | Classe | Evidência | Obrigação documental a resolver | Estado do texto |
|---|---|---|---|---|---|
| 1 | bge-m3 | **v1** (rota `/v1/embeddings`) | `app.py:164` e `app.py:270`: `aurora-embed-m3` | Aviso MIT. O texto versionado é o do repositório de código (© 2022 staoxiao); a licença dos **pesos** só está provada pelo cartão | No rascunho. A aplicação aos pesos está por confirmar |
| 2 | CPython | **v1** | runtime | Aviso PSF e texto PSF-2.0 | No rascunho |
| 3 | Granite 3.3 2B Instruct | **v1** | `translate.py:6`: aurora-fast | Apache-2.0: licença, NOTICE (se existir) e indicação de alterações (quantização) | No rascunho. Só há prova por cartão |
| 4 | Ollama | **v1** | `app.py:250` (`X-Aurora-Components ... ollama`) | Aviso MIT e avisos incluídos (llama.cpp/ggml) | MIT no rascunho. **Faltam os avisos incluídos** |
| 5 | certifi | **v1** (transitiva) | `httpx` e `httpcore` requerem `certifi`; `httpx` em `core_client.py:4` e `worker_client.py:3` | MPL-2.0: manter o aviso e **não modificar os ficheiros**. Texto MPL-2.0 completo | Aviso no rascunho. **Falta o texto MPL-2.0** |
| 6 | numpy | **v1 pelo §3 da Fase IV** (na Fase III era condicional): RAG de demonstração do core (`server/core_lab.py:164`, importação diferida com `use_demo_rag`). As outras importações (`tools/aurora_selector_v2.py`, `tools/selector_test.py` e `experimental/rc575/rc_creative.py`, que não está nas operações do worker) não são referenciadas por código de produção (`grep`). **Hoje é instalado e distribuído em qualquer caso** (`requirements.txt:4`) | idem | Reproduzir o LICENSE.txt do numpy (OpenBLAS, LAPACK, runtime GCC) enquanto estiver em `requirements.txt` | No rascunho (texto principal); os textos das partes incluídas já estão versionados |
| 7 | Pillow | **v1 pelo §3 da Fase IV** (na Fase III era condicional) às operações `pdf.read`, `pdf.search`, `ocr.read` e `vision.observe`: `rc_vision.py:9` importa `PIL` ao carregar o módulo, e a cadeia `rc_pdf.py:10` → `rc_ocr.py:12` → `rc_vision` faz com que **qualquer operação de PDF ou OCR o carregue**. Rotas: `/v1/documents/analyze`, `/v1/aurora/run` e `/v1/tasks` (tipo document); `/v1/images/analyze`, `/v1/aurora/run` e `/v1/tasks` (tipo image). **Hoje é instalado e distribuído em qualquer caso** (`requirements.txt:5`) | idem | LICENSE do Pillow e crédito ao FreeType Project | No rascunho |
| 8 | pydantic_core | **v1** (transitiva) | `fastapi` requer `pydantic>=2.9.0`, e `pydantic` requer `pydantic-core==2.50.5`; `fastapi` em `app.py:4` | Aviso MIT. Crates Rust ligadas estaticamente | MIT no rascunho. **Falta o inventário das crates** |
| 9 | pypdfium2 | **v1 pelo §3 da Fase IV** (na Fase III era condicional) às operações `pdf.read` (`orchestrator.py:117`, alcançada por `/v1/documents/analyze`, `/v1/aurora/run` e `/v1/tasks` (tipo document)) e `pdf.search` (operação do worker; nenhuma rota do gateway a chama) → `rc_pdf` → `rc_pdf_worker.py` | idem | Todos os BUILD_LICENSES (textos já versionados) | Incoerência **corrigida na Fase IV**: passou para `requirements.txt` (ver `REVISAO_PYPDFIUM2.md`) |
| 10 | Qwen3-4B-Instruct-2507 | **v1** | aurora-pro (`translate.py:6`) | Apache-2.0 | No rascunho |
| 11 | Qwen3-VL-4B-Instruct | **v1 pelo §3 da Fase IV** (na Fase III era condicional) à operação `vision.observe` (`orchestrator.py:292`), alcançada por `/v1/images/analyze`, `/v1/aurora/run` e `/v1/tasks` (tipo image) (`rc_vision.py:13`, `MODEL = "qwen3-vl:4b-instruct-q4_K_M"`) | idem | Apache-2.0 (prova só por cartão) | — |
| 12 | tessdata | **v1 pelo §3 da Fase IV** (na Fase III era condicional) à operação `ocr.read` (`orchestrator.py:296`, alcançada por `/v1/images/analyze`, `/v1/aurora/run` e `/v1/tasks` (tipo image)) e ao fallback de OCR dentro de `pdf.read` (alcançada por `/v1/documents/analyze`, `/v1/aurora/run` e `/v1/tasks` (tipo document)) | `rc_ocr.py:18` | Apache-2.0 | — |
| 13 | Tesseract | **v1 pelo §3 da Fase IV** (na Fase III era condicional): idem (12) | `rc_ocr.py:18-56`; o worker procura o binário | Apache-2.0 | — |

**Resumo (atualizado na Fase IV):**
- O §3 da Fase IV tornou **obrigatórias** na primeira versão comercial a leitura de PDF, o OCR, a análise de imagens, a pesquisa documental e a pesquisa semântica. As operações `pdf.read`, `ocr.read` e `vision.observe` ficam todas na v1.
- Consequência: os **13 componentes são necessários na v1**. Isto não os aprova: cada um continua à espera de aprovação individual.
- **numpy:** hoje só é importado pelo RAG de demonstração (`server/core_lab.py:164`). O `rank-bm25`, listado em `requirements.txt`, requer numpy mas só é importado por `tools/aurora_selector_v2.py`. A pesquisa semântica de produção fica obrigatória pelo §3. O numpy é classificado como v1 porque é distribuído (`requirements.txt:4`) e é a dependência natural dessa pesquisa.
- **pypdfium2:** a incoerência foi corrigida. Passou para `requirements.txt` depois da revisão em `REVISAO_PYPDFIUM2.md`.
- **Pillow:** necessário a qualquer operação de PDF ou OCR (cadeia de importação `rc_pdf` → `rc_ocr` → `rc_vision`).
- **Nenhum componente é puramente experimental** no código atual.

**Inventário completo de produção:** `data/inventory_p4.json` (23 distribuições Python na instalação limpa de `requirements.txt`, 13 diretas e 10 transitivas, com os ficheiros de licença e o sha256 de cada). Versões fixadas em `requirements.lock.txt` (raiz). Gerado por `make_inventory_p4.py`.

O rascunho `THIRD_PARTY_NOTICES.draft.md` é gerado por `make_inventory_p4.py` e inclui:
- todos os ficheiros de licença das 23 distribuições, lidos dos próprios wheels: os textos das bibliotecas nativas do Pillow e do pypdfium2, e o aviso MPL do certifi;
- o texto MPL-2.0 completo (`ae894b0`, idêntico ao SPDX atual);
- o Apache-2.0 canónico;
- os textos Unicode-3.0 e Unicode-DFS-2016;
- as 102 crates do `Cargo.lock` do pydantic_core com a licença do crates.io;
- o MIT do Ollama e do llama.cpp/ggml;
- Tesseract, tessdata, bge-m3, Granite, Qwen3-4B e CPython.

**Continua incompleto:**
- Qwen3-VL sem texto versionado;
- os módulos Go do binário Ollama dependem da versão instalada no Acer (inventário que exige autorização);
- as linhas de copyright de cada crate não foram recolhidas;
- vulnerabilidades das bibliotecas nativas não verificadas.

**Decisões do proprietário que isto exige:** (a) aprovar ou recusar cada um dos 13 componentes no manifesto; (b) autorizar o inventário do Acer (versão do Ollama); (c) decidir se o `requirements.lock.txt` passa a ser usado nas instalações; (d) decidir se o `rank-bm25` sai de `requirements.txt`, já que nenhum código de produção o importa.

**Fora destes 13:** fastapi, httpx, uvicorn, psutil, pydantic, pypdf, rank-bm25 e as 10 transitivas estão no inventário com a respetiva licença. Todas são permissivas segundo os metadados: MIT, BSD-3-Clause, Apache-2.0, PSF-2.0 e MIT-CMU. A situação de cada uma deve ser registada no manifesto antes da v1.

**Onde fica o ficheiro final:** proposta de `THIRD_PARTY_NOTICES` na raiz do pacote distribuído, só depois das aprovações. A decisão é do proprietário.
