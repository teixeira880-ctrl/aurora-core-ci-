# Evidência multimodal: as 18 capacidades da fase D

## Classes (as mesmas da fase I)
- **VERIFIED_REAL**: execução real observada pelo executor.
- **IMPLEMENTED**: código e testes do repositório OK, sem inferência real.
- **SIMULATED**: só com substitutos.
- **PARTIALLY_VERIFIED**: declarado por um colaborador num commit e não reproduzido.
- **BLOCKED** e **MISSING**.

**Nesta fase não correu nenhum modelo**: o contentor não tem GPU nem modelos e a decisão 8 não autoriza custos. Um endpoint, um mock ou um teste unitário **não** contam como funcionalidade real.

| # | Capacidade | Onde | Teste nesta fase | Classe |
|---|---|---|---|---|
| 1 | Conversação textual | Gateway → Core/Guardian → Ollama | Unified 604 OK (rotas, F03, quotas, com Core falso) | IMPLEMENTED; VERIFIED_REAL em CPU noutro ramo (`claude/aurora-intelligence`); produção PARTIALLY_VERIFIED |
| 2 | Análise de imagens (incl. visão no chat) | `extras.core_vision`, `visao_chat` | `test_p2_s11_vision` 6 OK; `ops/test_image_fallback` 3 OK | IMPLEMENTED (nativo nesta fase) · SIMULATED quanto ao modelo |
| 3 | Geração de imagens | `deploy/imagem` (Z-Image-Turbo), `extras.imggen` | autorização e encaminhamento (`test_p2_s10_extras`, `ops/test_extras`) | PARTIALLY_VERIFIED (`7181204`) |
| 4 | Edição de imagens | — | — | **MISSING**: especificação abaixo |
| 5 | Geração de vídeo | `deploy/video` (Wan 2.2 TI2V-5B) | autorização (`test_p2_s10_extras`) | PARTIALLY_VERIFIED (`96472a9`, `02464a2`) |
| 6 | Geração de áudio | som dos vídeos (MMAudio) | interruptor `AURORA_VIDEO_SOM` (`test_p2_ceo_guards`) | **BLOCKED** (licença não comercial); música **MISSING** |
| 7 | Síntese de voz | Piper (pt_PT, fr, es, en) | encaminhamento `falar` com motor `voice` | PARTIALLY_VERIFIED (`32daaca`); StyleTTS2 EXPERIMENTAL |
| 8 | Reconhecimento de voz | Whisper (GPU no servidor) | `test_stt` (WAV, worker); inferência real **ignorada**: falta `STT_MODEL`/`STT_WAV` | PARTIALLY_VERIFIED (`c86447c`) |
| 9 | Objetos 3D | `deploy/trellis`, `deploy/foto3d` | autorização `3d` exige imagem e `aurora-vision` | PARTIALLY_VERIFIED (`0fce9d6`, `d2ddb31`) |
| 10 | Leitura de PDF | worker `op_pdf_read` → `experimental/rc575/rc_pdf` (pypdfium2 e OCR Tesseract); visão no chat: PyMuPDF, bloqueado no perfil comercial | `test_p2_ocr_unavailable`, `phase2_test` (Unified); `experimental/rc575/test_rc_pdf` (laboratório, 97 OK e 1 erro por falta de `cv2`) | IMPLEMENTED |
| 11 | DWG e DXF | DXF: `plans_dxf`; DWG: LibreDWG → DXF | `DwgNative` (conversão substituída), testes DXF | DXF IMPLEMENTED · DWG IMPLEMENTED no código e SIMULATED na conversão; produção PARTIALLY_VERIFIED (`a7fd1b3`) |
| 12 | Leitura IFC | `plans_ifc`, `engines/ifc` | testes Unified; ficheiros IFC reais externos **ignorados** (`AURORA_IFC_REAL_DIR`) | IMPLEMENTED |
| 13 | Criação de Word | `office_writer.build_docx` (sem rota); app 1.19.0 no aparelho | testes Unified; oráculos `python-docx` ignorados (não instalados) | IMPLEMENTED (motor) · app PARTIALLY_VERIFIED |
| 14 | Excel com fórmulas | `office_writer.build_xlsx` escreve **só valores** (sem fórmulas, de propósito); app gera XLSX no aparelho | testes Unified | valores IMPLEMENTED · **fórmulas MISSING** no servidor: especificação abaixo |
| 15 | Criação de PDF | app (jsPDF, MIT) | — | PARTIALLY_VERIFIED (app); servidor MISSING |
| 16 | Criação de ZIP | app; `office_writer._zip` interno | — | PARTIALLY_VERIFIED (app) |
| 17 | Execução isolada de código | `code_exec.py` (namespaces Linux), `ops/sandbox_wasi` | `RealSandbox` 7/7 **executado de facto** neste contentor (rede cortada, memória limitada, segredos invisíveis); `bench_sandbox` 14 OK | **VERIFIED_REAL** quanto ao isolamento · **não ligado ao produto** |
| 18 | Pesquisa na internet | `websearch.py`, `extras.web` | `test_p2_websearch` 14 OK, `ops/test_extras` 31 OK | IMPLEMENTED · **desligada** (decisão 4) · sem pesquisa real feita |

## Especificações das capacidades em falta (não implementadas: dependem de modelos, custos ou licenças)
**4. Edição de imagens**
- Entrada: imagem e instrução; máscara opcional.
- Saída: nova imagem; o original fica guardado.
- Motor: modelo de edição com licença comercial a escolher pelo catálogo. Passo `imageedit` no `STEP_RULES` (`vision` + motor `imageedit`) e custo por imagem no ledger (S7).
- Testes:
  - recusa sem motor;
  - imagem acima de 2 MB reduzida ou recusada com 413;
  - marcação do conteúdo como gerado (AI Act).
- Bloqueio: modelo e licença por aprovar.

**6. Geração de áudio e música**
- Som para vídeo: as opções do `LICENSE_REGISTER.md` (MMAudio).
- Música:
  - passo `audiogen`, duração máxima por plano, custo medido por segundo gerado;
  - modelo com licença que permita uso comercial das saídas.
- Bloqueio: licença e custo.

**14. Excel com fórmulas (servidor)**
- Fórmulas só de uma lista permitida (SUM, AVERAGE, MIN, MAX, ROUND, IF, aritmética), sem referências externas nem macros.
- Valor em cache calculado pelo próprio motor exato (`exactmath`), para o ficheiro abrir correto sem recálculo.
- Testes de oráculo com `openpyxl` em desenvolvimento.
- Pode ser implementado sem decisões pendentes. Fica como **próximo incremento**; não foi feito nesta fase por prioridade.

**15. PDF no servidor**
- Reutilizar o `office_writer` com um gerador de PDF de licença permissiva.
- A licença é a escolher; **não** PyMuPDF (AGPL).

## Para passar a VERIFIED_REAL
Uma máquina GPU de ensaio autorizada (`DEPLOYMENT_PLAN.md`). Em cada capacidade:
- um pedido real com entrada fixa;
- a saída guardada em `evidence/`;
- tempo e memória GPU medidos.
