# Manifesto de licenças — 13 componentes a aguardar decisão do proprietário

**Estado: NENHUM componente foi aprovado neste trabalho.** Este documento é apenas a base de decisão que foi pedida. As aprovações continuam por preencher (`approval.document/approved_by/date = null`) em `docs/aurora-omega/approvals/first_version_manifest.json` (commit `ae894b0`, ramo `claude/zealous-hawking-hiq6uw`).

**Fontes.** Os dados vêm do manifesto acima e de `docs/aurora-omega/catalog/technologies.json` (mesmo commit), nos campos `licenses`, `integration`, `notes` e `conditions`. A coluna "grau" indica o tipo de prova da licença:
- `fetched_text`: texto obtido da fonte oficial;
- `shipped_text`: texto incluído na distribuição instalada;
- `card_metadata`: apenas o metadado do cartão do modelo.

Finalidades: confirmadas por `git grep` no mesmo commit (ficheiro:linha indicado) ou marcadas *inferido*. As obrigações descritas são as gerais da licença declarada. **Isto não é parecer jurídico.** As condições específicas são as que estão registadas no manifesto.

| # | Componente | Licença declarada (grau) | Finalidade na Aurora | Obrigações | Restrições / pontos em aberto | Decisão necessária |
|---|---|---|---|---|---|---|
| 1 | bge-m3 (BAAI) | MIT, pesos (`card_metadata`) | Embeddings servidos em `/v1/embeddings` como `aurora-embed-m3` (`aurora_unified/app.py:315`; Ollama `bge-m3:latest`), em produção no Acer | Manter o texto MIT e o aviso de copyright em cada distribuição | O ficheiro distribuído pelo Ollama é um modelo MIT por preencher ("[year] [fullname]"); a proveniência dos dados de treino não foi avaliada (direitos de autor / transparência do AI Act); a build quantizada é um derivado (registar tag e digest); a ascendência do modelo não foi traçada | Aceitar as condições ou exigir a avaliação dos dados de treino primeiro |
| 2 | CPython (PSF) | PSF-2.0 (`fetched_text`) | Runtime da aplicação (3.12.x) | Manter o aviso de copyright da PSF e o texto da licença | O binário instalado no Acer (instalador, runtimes incluídos) não foi inventariado | Inventário do Acer (exige autorização própria) e depois aprovação |
| 3 | Granite 3.3 2B Instruct (IBM) | Apache-2.0, pesos (`card_metadata`; o repositório HF não tem ficheiro LICENSE) | Modelo rápido (aurora-fast, Ollama `granite3.3:2b`) | Apache-2.0: manter a licença e o NOTICE; assinalar as alterações; a licença inclui concessão de patentes | Dados de treino não avaliados; derivado quantizado; base `granite-3.3-2b-base` = apache-2.0 (só pelo metadado) | Aceitar com a prova limitada ao cartão, ou pedir confirmação ao fornecedor |
| 4 | Ollama | MIT (`fetched_text`) | Servidor local de modelos (loopback) | Manter o aviso MIT | Inclui llama.cpp/ggml (MIT); os avisos de terceiros incluídos não foram recolhidos; a versão instalada não está registada | Inventário do Acer e depois aprovação |
| 5 | certifi | MPL-2.0 (`shipped_text`) | *Inferido*: dependência transitiva (não fixada diretamente em `requirements.txt`); finalidade presumida: certificados CA para HTTPS | Uso sem modificações: manter o aviso. Se os **ficheiros** do certifi forem modificados, essas modificações têm de ser publicadas em MPL-2.0 (copyleft ao nível do ficheiro) | Não modificar os ficheiros do pacote | Aprovar o uso sem modificações |
| 6 | numpy 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 (`shipped_text`) | Fixado em `requirements.txt:4`; importado em `experimental/rc575` (visão/OCR/criativo) e em `aurora_unified/tests/make_fixtures.py` | Reproduzir o LICENSE.txt do numpy, incluindo OpenBLAS e LAPACK (BSD-3) e o runtime GCC (GPL-3.0+ com GCC Runtime Library Exception) | A wheel Windows inclui msvcp140.dll, com termos de redistribuição da Microsoft que não foram lidos | Aprovar depois de ler os termos da Microsoft |
| 7 | Pillow 13.0.0 | MIT-CMU (`shipped_text`) | Fixado em `requirements.txt:5`; importado em `experimental/rc575` (visão/OCR/criativo) e em fixtures de teste | Reproduzir o LICENSE do Pillow (bibliotecas incluídas). O FreeType é usado sob a FTL, cuja cláusula de crédito obriga a mencionar o FreeType Project na documentação | O texto LGPL/GPL do aviso do xz cobre as ferramentas, não a liblzma incluída (0BSD) | Aprovar e acrescentar o crédito FreeType |
| 8 | pydantic_core 2.50.5 | MIT (`shipped_text`) | *Inferido*: dependência transitiva de `pydantic==2.14.4` (`requirements.txt:7`), não fixada diretamente | Manter o aviso MIT | Extensão Rust compilada: as licenças das crates ligadas estaticamente não foram inventariadas | Inventário cargo da tag de release e depois aprovação |
| 9 | pypdfium2 5.15.2 | BSD-3-Clause, Apache-2.0 e licenças das dependências (`shipped_text`) | Leitura de PDF (candidato, opcional, fora de produção) | Reproduzir todos os avisos BUILD_LICENSES: FreeType (FTL), IJG/libjpeg-turbo, ICU, abseil, lcms, openjpeg, libpng, libtiff, zlib, V8 | Builds musl: libgcc/libstdc++ com exceção GCC; a wheel Windows não foi inspecionada. Segurança: PDFs não confiáveis só num processo isolado | Decidir se entra; se entrar, aprovar com os avisos |
| 10 | Qwen3-4B-Instruct-2507 | Apache-2.0, pesos (`fetched_text`, LICENSE na revisão fixada) | Modelo principal (aurora-pro, Ollama `qwen3:4b-instruct-2507-q4_K_M`) | Apache-2.0 (como no #3) | Dados de treino não avaliados; derivado quantizado; ascendência não traçada | Aceitar as condições |
| 11 | Qwen3-VL-4B-Instruct | Apache-2.0, pesos (`card_metadata`; sem LICENSE no HF) | Visão (aurora-vision); EXPERIMENTAL, fora de produção | Apache-2.0 | As mesmas do #10, com prova só pelo metadado | Aceitar ou pedir prova adicional |
| 12 | tessdata (eng, por) | Apache-2.0 (`fetched_text`) | Dados de OCR; EXPERIMENTAL | Apache-2.0 | Não está registada a variante instalada (tessdata, _fast ou _best) | Inventário do Acer e depois aprovação |
| 13 | Tesseract OCR | Apache-2.0 (`fetched_text`) | Motor de OCR; EXPERIMENTAL | Apache-2.0 | Binário instalado não inventariado | Inventário do Acer e depois aprovação |

Quatro componentes (#2, #4, #12, #13) dependem de um inventário do Acer; o #6 depende da leitura dos termos de redistribuição da Microsoft. **Esse inventário exige uma autorização própria**: o Acer não foi tocado.

## Componentes novos do laboratório C360 (Fase II) — também a aguardar aprovação

Estes componentes **não são de produção**. Não foram adicionados ao manifesto e não estão em `requirements*.txt`.

| Componente | Licença (prova) | Finalidade | Obrigações / notas | Estado |
|---|---|---|---|---|
| ezdxf 1.4.5 | MIT (metadado PyPI do pacote instalado) | **Apenas oráculo de teste** do leitor DXF (o leitor em si usa só stdlib) | Manter o aviso MIT se for redistribuído | Só no venv de teste; o teste salta se faltar |
| llama-cpp-python 0.3.38 | MIT (metadado do pacote) | Runtime da avaliação de modelos em CPU (laboratório) | Inclui llama.cpp/ggml (MIT); avisos de terceiros não recolhidos | Só em venv de laboratório |
| Qwen2.5-1.5B-Instruct GGUF (rev. 91cad511) | Apache-2.0 (ficheiro LICENSE lido) | Avaliação | Apache-2.0; dados de treino não avaliados | Pesos só no scratchpad, não versionados |
| granite-3.3-2b-instruct GGUF (rev. 7cdf86cc) | Apache-2.0 (só cartão, sem LICENSE) | Avaliação | Como no #3 | Idem |
| Qwen3-4B GGUF (rev. bc640142) | Apache-2.0 (ficheiro LICENSE lido) | Avaliação | Apache-2.0; dados de treino não avaliados | Idem |
| IfcOpenShell 0.9.0.post1 | LGPL-3.0-or-later (metadado do pacote instalado) | **Apenas oráculo de teste** do leitor IFC (`make_fixtures.py`, `make_real_oracle.py`); o leitor `plans_ifc.py` usa só stdlib | Não é distribuído nem importado pelo produto | Só no venv de laboratório |
| Duplex_A_20110907.ifc (2,4 MB, **versionado** em `plans/ifc_fixtures/real/`) | CC BY 4.0 (README da pasta de origem, coleção comunitária da buildingSMART) | Dados de teste reais do leitor IFC | Atribuição em `ifc_fixtures/real/README.md`; cópia sem alterações (sha256 igual ao oid LFS) | Dados de teste, não código |
| Clinic_Architectural.ifc, Duplex_M_20111024_ROOMS_AND_SPACES.ifc, `example project location.ifc` (IFC4) | CC BY 4.0 (termos de contribuição do repositório de origem) | Regressão opcional (`AURORA_IFC_REAL_DIR`) | **Não versionados**; só o oráculo e o sha256 em `real/external_oracle.json`; atribuição no README | Descarregados à parte |
