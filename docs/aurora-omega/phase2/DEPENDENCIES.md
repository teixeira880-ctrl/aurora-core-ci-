# Omega fase II — Separação de dependências e análise do OpenCV

Data: 2026-12-04. Ramo: `claude/zealous-hawking-hiq6uw`. Revisão técnica do executor; não é parecer jurídico.

## 1. Grupos

| Grupo | Ficheiro | Comercial | Conteúdo |
|---|---|---|---|
| Core | `requirements.txt` | sim | API, Unified, Supervisor, Dashboard |
| Workers de produção | `requirements/workers.txt` | sim | Core + `pypdfium2` (único import de terceiros dos motores carregados pelo worker, além de PIL já no Core) |
| Motores de construção | `engines/**/*.csproj` (NuGet) | condicional | DWG/IFC; binários instalados no Acer não inventariados |
| Inferência | Ollama + modelos (`models/manifest.json`) | condicional | fora do pip; nada instalado nesta sessão |
| Visão / conhecimento | — | — | ainda sem dependências pip próprias; entram como grupos novos só após o gate |
| Laboratório | `requirements/lab.txt` | **não** | workers + wasmtime, playwright, reportlab, opencv-contrib-python |
| Desenvolvimento e testes | `requirements/dev-test.txt` | **não** | workers + playwright, reportlab |
| Compatibilidade | `requirements-lab.txt` | não | apenas `-r requirements/lab.txt` |

**Como foi decidido o grupo workers.** Percorri a AST dos motores que o worker carrega (`aurora_unified/worker.py:169`, diretório `AUA_RC_DIR`). Só `pypdfium2` (rc_pdf_worker) e `PIL` (rc_vision) são de terceiros. O `rc_ocr` usa o executável Tesseract, fora do pip.

O `wasmtime` só é usado por `experimental/rc575/rc575_sandbox.py` e pelos módulos experimentais que o importam. A capacidade `sandbox` está desativada por política (`aurora_unified/registry.py:60`), por isso o wasmtime fica no lab. Isto corrige `LEARNING_LAB.md`, que o dava como dependência de produção.

**Verificação empírica do grupo workers** (`evidence/workers_only_venv/`). Venv limpo, criado só com `requirements/workers.txt` (Python 3.13; `pip_freeze.txt` sem wasmtime, playwright, reportlab nem opencv). Stack completa arrancada com esse Python:

| Suite | Resultado | Referência |
|---|---|---|
| `worker_test_container` | 14 PASS / 1 FAIL `pdf.search` | igual |
| `worker_cancel_test_container` | 5/5 | igual |
| `phase2_test` (stub v2) | 31 PASS / 1 FAIL `science` | igual |

Nenhum `ImportError` nos registos. O fecho transitivo dos imports dos módulos carregados pelo worker (`rc_pdf`, `rc_pdf_search`, `rc_pdf_worker`, `rc_ocr`, `rc_vision`, `rc_table`, `rc577_science`, `rc59_research`, `rc575_generate`) não chega a `rc575_sandbox`, `rc576_memory` nem `rc575_contracts`. Os únicos imports de terceiros são `pypdfium2` e `PIL`.

**Contaminação.** Os grupos comerciais (core e workers) não incluem nenhum pacote do lab, o que foi verificado nas SBOM da matriz: `docs/aurora-omega/sbom/matrix/`, com core 42, workers 43 e lab 29 componentes, idênticos nos 4 alvos. O charset-normalizer entra apenas por via do reportlab e só existe nas árvores lab.

## 2. SBOM e CI

- Matriz local: `sbom.py --site` sobre árvores `pip install --target --platform --python-version --only-binary=:all:`, sem executar código dos pacotes. Foram gerados 12 ficheiros: (Linux, Windows) × (3.12, 3.13) × (core, workers, lab).
  - Resultado do gate: core 0 falhas; workers 0 falhas; lab 1 falha (opencv, `LEGAL_REVIEW_REQUIRED`).
- CI efetivamente executado: run 47309657183, em d19db98, com o gatilho `push` que foi entretanto removido.
  - 8 jobs comerciais com sucesso: core e workers × ubuntu/windows × 3.12/3.13.
  - 4 jobs lab falham no passo "licence gate" com `FAIL pypi-opencv-contrib-python 4.10.0.84: licence state LEGAL_REVIEW_REQUIRED`. Os jobs lab estão marcados `continue-on-error`.
  - Utilização do Actions: 12 jobs, 323 s no total (run de 48 s). Arredondado por job: 6 min em Linux e 6 min em Windows, ou seja, cerca de 18 min da quota, porque nos repositórios privados o Windows conta a dobrar. O endpoint `timing` devolve 0 ms faturáveis, e o significado disso não foi verificado. O push do ramo do incremento não disparou nenhum run, porque `cf610bf` não tem workflows.
  - Os artefactos SBOM do CI não puderam ser descarregados através do proxy desta sessão. A evidência do CI são as conclusões e os registos dos jobs, não os ficheiros.
- O gate está operacional para os grupos comerciais **em CI**. Ainda não usa `--require-approval`, porque não há aprovações documentais registadas.

## 3. OpenCV (lab apenas)

| Facto (inspeção das wheels 4.10.0.84) | Evidência |
|---|---|
| Declara Apache 2.0 | METADATA |
| `LICENSE-3RD-PARTY.txt`: "FFmpeg is redistributed within all opencv-python packages" | headless, Linux |
| `LICENSE-3RD-PARTY.txt`: "Qt 5 is redistributed within non-headless opencv-python Linux and macOS packages" | idem |
| Windows: `cv2/opencv_videoio_ffmpeg4100_64.dll` | headless e contrib |
| Linux headless: libavcodec, libavformat, libavutil, libswscale, libswresample, libvpx, libssl/libcrypto 1.1, libopenblas, libgfortran, libquadmath | listagem da wheel |

**Utilização na Aurora:** apenas `rc_video` e `benchmark_creative`, ambos experimentais. Nenhum motor do worker o importa.

**Decisão:** o opencv mantém-se `LEGAL_REVIEW_REQUIRED` e fora da instalação comercial. Não foi verificada, nesta sessão, a configuração de compilação do FFmpeg incluído, ou seja, se foi compilado com `--enable-gpl` ou só em modo LGPL.

### Alternativas inspecionadas

Método: `pip download --only-binary --platform`, depois leitura do zip. Nada foi instalado nem executado.

| Pacote | Declarado | Código nativo incluído | Avaliação |
|---|---|---|---|
| `opencv-python-headless` 4.10.0.84 | Apache 2.0 | FFmpeg (LGPL), libvpx, OpenSSL 1.1, OpenBLAS, libgfortran | Sem Qt, mas continua a incluir FFmpeg. Não resolve. |
| `av` (PyAV) 14.2.0 Linux / 19.0.2 Windows | BSD-3-Clause | FFmpeg **e libx264 / libx265**, em ambos os SO. A licença upstream destas bibliotecas é GPL; o texto GPL não vem incluído na wheel | Pior: a licença declarada não descreve o binário. Bloquear. |
| `imageio-ffmpeg` 0.7.0 / 0.8.2 | BSD-2-Clause | executável `ffmpeg` de 80–105 MB em `binaries/` | Invisível para a deteção de `.so`/`.dll`. Bloquear até inventário. |

**Conclusão.** Nenhuma wheel pré-compilada com vídeo estudada é limpa. A alternativa comercialmente defensável é dupla:

1. Para imagem, usar Pillow, que já está no Core e cujas notas foram revistas. Mais funções de OpenCV exigem uma build própria de OpenCV sem `videoio`/FFmpeg, que não foi feita aqui.
2. Para vídeo, usar um FFmpeg compilado pela Aurora em modo LGPL, com ligação dinâmica e ficheiros de licença, ou não suportar vídeo comercialmente.

As duas exigem decisão do proprietário e revisão jurídica.

**Limitação da revisão Linux.** `--platform manylinux2014_x86_64` escolhe wheels mais antigas quando existem variantes `manylinux_2_28`: o `av` resolveu para 14.2.0 em Linux e para 19.0.2 em Windows. Uma instalação Linux real pode receber outras wheels, com outras bibliotecas incluídas (Pillow, numpy). A matriz Linux deve ser repetida com a etiqueta da máquina de destino.

**Limitação do detetor.** O `wheel_review.py` procura `.so`/`.dll` e não deteta executáveis sem extensão, como no imageio-ffmpeg. Para qualquer pacote novo é preciso uma listagem manual do zip.

## 4. Estado no Acer

O conteúdo efetivamente instalado no Acer não é conhecido nesta sessão: venvs do Core e do worker, `.venv-vision`, Tesseract, Ollama, .NET e binários DWG/IFC. As SBOM descrevem os ficheiros de requisitos, não a máquina. Inventariar o Acer exige autorização própria (CLAUDE.md).
