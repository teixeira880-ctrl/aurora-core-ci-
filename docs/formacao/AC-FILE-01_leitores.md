# Leitura de ficheiros — os formatos do ConstruPilot (2026-12-06)

Formatos usados no ConstruPilot (pesquisa no código do backend): PDF, DXF, DWG, IFC, RVT, NWD/NWC, DGN, XLSX, XLS, DOCX,
CSV, TXT, JSON, XML, PNG, JPG/JPEG e WEBP. O ConstruPilot lê RVT, NWD e DGN pelo Autodesk Model Derivative, na nuvem e com
créditos Autodesk.

## O que a Aurora passou a ler

O módulo é `aurora_unified/file_readers.py`, em Python puro e sem dependências novas no PC. Corre no worker isolado (`file.read`).

| Formato | O que extrai | Conferido com |
|---|---|---|
| DXF (ASCII) | versão, unidades ($INSUNITS), camadas, comprimentos (linhas, polilinhas, arcos, círculos), áreas de polilinhas fechadas, cotas (com a medida), textos/MTEXT, blocos inseridos | ezdxf (fixture do ConstruPilot e desenho em mm) |
| XLSX | folhas, células, fórmulas (valor em cache) | orçamento real do ConstruPilot |
| XLS (BIFF8) | folhas, texto (SST com CONTINUE), números, RK/MULRK, resultados de fórmulas | xlrd |
| DOCX | parágrafos e tabelas | python-docx |
| RVT / RFA | versão do Revit, build, último caminho gravado, worksharing, lista de partes, pré-visualização PNG | olefile (contentor) |
| DGN | v7 (ISFF) ou v8 (OLE): identificação e partes | — |
| NWD / NWC | identificação | — |
| TXT, JSON/GeoJSON, XML | texto e estrutura (XML com DTD/entidades é recusado por segurança) | — |
| WEBP, TIFF, BMP, GIF | conversão para PNG e depois a mesma visão e OCR das imagens | Pillow |
| PDF, PNG/JPG, CSV, DWG, IFC | já existiam (rc_pdf, visão/OCR, tabela, dwg.exe, ifc.exe) | — |

O conteúdo lido entra no pedido ao modelo como facto ("não inventes o que não está lá"). As referências citadas a partir do ficheiro contam como fundamentadas.

## Limites honestos

- RVT, NWD e DGN: a geometria, as famílias e os parâmetros estão em partes comprimidas proprietárias. A Aurora diz isso e pede uma exportação para IFC ou DXF. Ler o modelo completo exigiria o Autodesk Model Derivative (nuvem, credenciais e créditos), o que é uma configuração externa que não fiz sem autorização.
- DXF binário: não é lido. Não são medidos SPLINE, ELLIPSE, HATCH e POLYLINE antiga. A geometria dentro de blocos não é expandida.
- Tamanho máximo por ficheiro: 8 MB, por omissão (`MAX_FILE`). Muitos RVT/DWG reais são maiores.
- Um ficheiro por pedido.
- A lista de motores das chaves (`aua_defs.ENGINES`) não foi alterada, porque aparece no Dashboard. Uma chave limitada a uma lista de motores não terá `readfile` até alguém o acrescentar.

## Medição

- Antes: estes tipos davam HTTP 400 "Unsupported file type" (o TXT era aceite mas ignorado).
- Depois (inferência real no PC, 06/12/2026, modelo qwen3 4B):

| Execução | Itens | Resultado | Evidência |
|---|---|---|---|
| fich3 | F01–F09 | 8 OK, 1 PARCIAL (F06 RVT: não sugeriu IFC e acrescentou pressupostos de cálculo inventados) | `ficheiros_AC-FILE-01_fich3.json` |
| fich3 | F10 WEBP | HTTP 502: o motor de visão devolve 404 (modelo `qwen3-vl:4b-instruct-q4_K_M` não instalado no PC, ver `ollama_modelos_pc_2026-12-06.txt`) | `diagfich3.log` |
| fich4, após correção | F06 | OK: versão 2024 e "exportar para IFC/DWG/DXF", sem pressupostos inventados | `ficheiros_AC-FILE-01_fich4_F06.json` |
| fich5, após correção | F10 | FALHOU, mas com abstenção honesta (HTTP 200) em vez de 502: sem visão nem texto de OCR neste PC | `ficheiros_AC-FILE-01_fich5_F10.json` |

| instalação (autorizada pelo utilizador em 06/12/2026, 03:40) | — | `ollama pull qwen3-vl:4b-instruct-q4_K_M` (3,3 GB) e Tesseract 5.4.0 (winget UB-Mannheim.TesseractOCR) | `instalacao_visao_ocr_pc_2026-12-06.txt` |
| fich6 | F10 | OK: "7" (motor de visão) | `ficheiros_AC-FILE-01_fich6_F10.json` |
| **fich7, exame completo numa só sessão** | F01–F10 | **10/10 = 100 %** | `ficheiros_AC-FILE-01_fich7_completo.json` |

Resultado medido: 10/10 com inferência real no PC. O AC-FILE-01 já não é um conjunto de reserva: as correções foram feitas olhando para ele. Para medir a generalização, é preciso um exame novo com ficheiros diferentes.

Correções genéricas desta ronda (com testes em `ops/test_image_fallback.py`):
- Os limites do leitor (por exemplo, "exporte para IFC") entram no contexto do modelo. Sem pedido de cálculo, o modelo não deve acrescentar pressupostos de cálculo.
- Se o motor de visão falhar (`engine_failure`), a Aurora tenta o OCR. Sem texto, abstém-se com uma explicação. Timeouts e serviço ocupado continuam a ser erro.

## Autodesk APS para RVT, RFA, NWD, NWC e DGN (06/12/2026)

`aurora_unified/aps_md.py` envia o modelo para o Autodesk Model Derivative e soma as propriedades `Dimensions` de cada elemento (Length, Area, Volume), por categoria. Usa a mesma aplicação APS da ConstruPilot, mas com código e armazenamento próprios: a ConstruPilot não foi alterada.
- As credenciais ficam só em `C:\temp\aurora-run\secrets\aps.env`, criadas com `CONFIGURAR_AUTODESK.cmd`, que pede o segredo sem o mostrar. Nunca aparecem nos registos nem nas respostas.
- Créditos Autodesk: só há envio quando a pergunta pede medições ou elementos. Há uma tradução por ficheiro (hash), com o resultado guardado em cache; uma tradução pendente ou incerta nunca é relançada.
- Modelos BIM até 100 MB (`MAX_FILE_BIM`) pelo `/v1/files`. Os outros tipos mantêm os 8 MB.
- Testes: `ops/test_aps_md.py` (8 testes, contra uma Autodesk simulada). Estado: falta a validação real, à espera das credenciais no PC.

### Primeiro teste real com a Autodesk (06/12/2026)

O ficheiro é `racbasicsampleproject.rvt` (18,6 MB), o projeto de exemplo oficial da Autodesk, descarregado pelo utilizador. Houve uma única tradução Model Derivative; as execuções seguintes releram os metadados sem nova tradução.

| Execução | Resultado |
|---|---|
| apsrvt1 | Tradução real OK (161 s). Agrupava por família, porque as propriedades da Autodesk não trazem a categoria Revit: dava 3 portas em vez de 11. A 2.ª pergunta deu HTTP 500 (formatação a partir da cache). |
| apsrvt2 | Categorias pela árvore de objetos. Dava 239 paredes, porque contava os painéis das fachadas-cortina. |
| **apsrvt3** | **Paredes 55, pavimentos 8, portas 11, janelas 17; área das paredes 1058,87 m², dos pavimentos 442,33 m², volume das paredes 198,96 m³** |

Verificação independente, feita sobre as propriedades brutas guardadas (instâncias «Nome [id]», sem usar a árvore): 46 Basic Wall + 9 Curtain Wall = 55; 7 + 3 + 1 portas = 11; 15 + 2 janelas = 17; 8 pavimentos; áreas 1058,868 m² e 442,332 m²; volume 198,955 m³. Os valores coincidem com a resposta da Aurora.

Nota: a área das paredes inclui as 9 fachadas-cortina (envidraçadas). As 46 paredes correntes somam 899,45 m².

### Modelo do utilizador `casa_tnta.rvt` (06/12/2026)

O ficheiro tem 11,2 MB e o build 20080321_1900 (Revit 2009).
- **Teste 1:** a Autodesk recusou-o ("old version of Revit which we don't support", mínimo Revit 2015). O modelo local **inventou** valores ("4 paredes, 40 m²"), uma falha grave.
- **Correção:**
  - versão lida a partir dos bytes UTF-16 do BasicFileInfo, sem usar parser;
  - ficheiros RVT anteriores ao Revit 2015 já não são enviados à Autodesk;
  - qualquer falha da Autodesk numa pergunta de medição leva a uma **abstenção determinística**, sem passar pelo modelo, com a versão e o que fazer (gravar num Revit recente, ou exportar para IFC ou DXF).
- **Teste 2:** abstenção correta em 94 ms, sem nenhuma chamada à Autodesk.
- **Regressão** AC-FILE-01 (fich9): 10/10.
- **Leitor local:** limpa os CR/LF desalinhados dos ficheiros antigos e deduz a versão provável a partir da data do build.

### Modelo de instalações da Autodesk `rmebasicsampleproject.rvt` (06/12/2026)

O ficheiro tem 32,4 MB e houve uma tradução (172 s).
- **Teste 1:**
  - certos: aparelhos sanitários 11, difusores e grelhas 309, tubagens 918,33 m, condutas 1453,40 m;
  - **errado:** equipamentos mecânicos 0 (o modelo tem 47).
  - Causa: `file_context` só passa ao modelo as linhas com palavras da pergunta, e «equipamentos mecânicos» não encontrava «Equipamento mecânico».
- **Correção:** a pesquisa usa o radical das palavras (6 letras), com o teste `FileContextStems`, e o resumo da Autodesk ficou mais compacto.
- **Teste 2** (pela cache): 11, 47 e 309; 918,33 m e 1453,40 m. Tudo certo.
- **Verificação independente**, sobre as propriedades brutas: 491 «Pipe Types [id]» somam 918,334 m; 733 condutas retangulares e redondas somam 1453,402 m; 5 sanitas + 2 urinóis + 4 lavatórios = 11.
- **Regressão** AC-FILE-01 (fich10): 10/10.
- **Nota:** as 113 condutas flexíveis (155,56 m) estão numa categoria própria e não entram em «condutas».
