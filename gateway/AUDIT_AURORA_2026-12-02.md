# Auditoria da Aurora - 2026-12-02 (estatica; nada foi executado no Windows)

Legenda "Testado com motor real": NAO = eu nao executei. "Reportado" = resultado que a propria documentacao da Aurora declara (nao reproduzido por mim).

## 1. Onde esta cada coisa (evidencia)
| Linha | Local | Estado |
|---|---|---|
| A. Servidor API (porta 8000) | C:\AuroraAPI\server (17 modulos, FastAPI, Ollama) | main.py v0.2.0; v90_inventory diz 0.9.0-rc0.1, production_ready=False, 9 release gates PENDING; vision/voice/agents = NOT_INTEGRATED |
| B. Laboratorio RC5.x | C:\AuroraAPI\experimental\rc575 (branch local lab/rc575) | baseline RC5.7.4E -> RC5.7.5/6/7 -> API RC5.8 -> RC5.9; 17 suites de teste; CLI/stdlib HTTP, NAO ligado ao servidor 8000 |
| C. Motores .NET | C:\AuroraAPI\engines\dwg, \ifc (RC4.6/RC4.7, ACadSharp, GeometryGym) | leitores DWG/IFC com ficheiros de teste; sem rota na API |
| D. Ambiente de visao | C:\AuroraAPI\.venv-vision (paddleocr, cv2, ezdxf, shapely, pypdfium2, pandas) | bibliotecas presentes; NAO tem fastapi/uvicorn |
| E. Repos GitHub (Aurora, -Aurora-Autonomous-Platform, Aurora-OS-Native) | clonados em leitura | sistema empresarial (core/finance/law/rh/orbita/marketing). Sem motor Ollama/router/PDF/plantas. Linhagem face a RC5 NAO confirmada (diz-o o AURORA_CURRENT_STATE) |
| F. Auditoria ConstruPilot | Downloads\aurora_construpilot e knowledge\CONSTRUPILOT_AURORA_AUDIT | documentos, sem codigo Aurora. Duas copias divergentes (inventario 28 KB vs 713 KB; 119 vs 134 ferramentas) |

"RC5.7.2B": nao aparece em nenhum ficheiro lido. O rotulo mais proximo e RC5.7.4E (baseline) e RC5.9 (mais recente). A linhagem exata tem de ser confirmada por ti.

## 2. Matriz de componentes
| Componente | Versao | Localizacao | Local | Via API 8000 | Testado c/ motor real | Resultado | Limitacoes |
|---|---|---|---|---|---|---|---|
| Chat / modelos aurora-fast, aurora-pro | 0.2.0 | server/main.py | sim | sim | NAO | - | alias -> granite3.3:2b, qwen3:4b-instruct-2507-q4_K_M |
| Guardian | 0.8.8.8 | server/v888_guardian.py | sim | middleware /v1 | NAO | - | 1 pedido ativo para todo o /v1; 2 MB; 15 s |
| Phoenix (pin/probe de modelos) | 0.8.8.9 | server/v889_phoenix.py | sim | sim | NAO | - | production_failover=False |
| Router/classificacao + /v1/core/ask + revisao por 2.o modelo | 0.6.0 | server/core_lab.py | sim | sim | NAO | - | por palavras-chave; vision=False; tool_execution=False; RAG so sintetico |
| Calculo deterministico (volume de betao) | - | server/compute.py, v8_lab.py | sim | sim | NAO | assert 46.224 no proprio ficheiro | so volume; sem dimensionamento |
| Conhecimento lexical PT/FR | 0.8.1 | v81_knowledge.py | sim | sim | NAO | - | so pesquisa lexical |
| Investigacao/web/leitor/evidencia | 0.8.2-0.8.5 | v82-v85 | sim | sim | NAO | - | hosts permitidos; sem URL arbitrario; sem PDF no leitor |
| Raciocinio com validacao de citacoes | 0.8.6/0.8.7 | v86, v87 | sim | sim | NAO | - | sem verificacao semantica |
| Memoria com aprovacao manual + raciocinio sobre memoria | 0.8.8.x | v88, v881 | sim | sim | NAO | - | conflict guard numerico |
| Sandbox WASI, simbolico, contratos, gerador de codigo | RC5.7.5-B | rc575_*.py | sim (Windows) | NAO | NAO | reportado: 22 testes, 5/5 contratos hibridos | bateria inicial 4/9 e 1/5 antes da correcao |
| Memoria de competencias SQLite | RC5.7.6 | rc576_memory.py | sim | NAO | NAO | reportado: 5 competencias admitidas | - |
| Ciencia com limite de erro | RC5.7.7 | rc577_science.py | sim | NAO (porta 8765 propria) | NAO | reportado: 115/115 + 28 | so polinomios sinteticos |
| API RC5.8 + pesquisa RC5.9 | RC5.8/5.9 | rc58_api.py, rc59_research.py | sim | NAO | Linux VM: rc59 4/4 OK | reportado 43/43 e 11/11 | tokens por ambito; sem multiutilizador |
| Tabelas CSV exatas | RC5.x | rc_table.py | sim | NAO | Linux VM: 5/5 OK | reportado 59 testes | so CSV |
| PDF (PDFium + OCR) e pesquisa com proveniencia | RC5.x | rc_pdf*.py | sim | NAO | NAO | reportado (fixture de 4 paginas) | falta isolamento de privilegios p/ PDFs hostis |
| OCR (Tesseract) | RC5.x | rc_ocr.py | sim | NAO | NAO | reportado | recortes indicados pelo operador |
| Visao (Ollama VL) | RC5.x | rc_vision.py | sim | NAO | NAO | reportado 5/5 sinteticos | sem plantas/desenhos tecnicos reais |
| Audio/Video/Creative | RC5.x | rc_audio/video/creative.py | sim | NAO | NAO | reportado | audio so EN-US; licenca FFmpeg GPL |
| Agentes de laboratorio | RC5.x | rc_agent*.py | sim | NAO | NAO | reportado | so leitura, 8 passos |
| Studio, identidades, conversa, backup de espacos | RC5.x | rc_studio/identity/conversation.py | sim | NAO | NAO | reportado | sem multiutilizador comercial |
| DWG / IFC | RC4.6 / RC4.7 | engines/dwg, engines/ifc | executaveis compilados | NAO | NAO | - | nao audito o codigo C# em detalhe |
| Interpretacao de plantas / desenhos tecnicos | - | NAO ENCONTRADO como modulo | NAO | NAO | - | - | existem so bibliotecas (paddleocr, ezdxf, shapely) e leitores DWG/IFC; sem pipeline validado |
| Extracao estruturada de documentos | - | NAO ENCONTRADA como modulo | NAO | NAO | - | - | rc_pdf devolve texto/paginas, nao esquema JSON |
| Execucao de ferramentas | - | desativada de proposito | - | - | - | - | tool_execution=False |

## 3. Conflitos entre linhas
1. A e B sobrepoem-se (memoria, pesquisa lexical, raciocinio com citacoes) com bases de dados e modelos de autenticacao diferentes (uma chave unica vs tokens por ambito vs identidades).
2. Ambientes Python separados: .venv tem fastapi/uvicorn; .venv-vision tem paddle/cv2/ezdxf mas nao fastapi. Fusao direta nao e segura; usar fronteira de processo.
3. Concorrencia: Guardian =1 pedido ativo; Studio = 1 inferencia; o Ollama e partilhado por tudo.
4. O contrato da ConstruPilot (AURORA_API_CONTRACT.md) exige /v1/responses, /v1/messages (Anthropic), /v1/files, /v1/embeddings, /v1/audio/*, e diz que os motores deterministicos ficam na ConstruPilot. O teu pedido pede endpoints proprios (/v1/calculations, /v1/documents/analyze...). Terao de coexistir.
5. Armadilha do contrato: 401/402 ou 429 com "quota" desativam a chave OpenAI da ConstruPilot. Sobrecarga deve ser 503 + Retry-After.

## 4. Nao auditado (por falta de acesso ou de execucao)
- Nada foi executado no Windows (Desktop Commander offline; a VM e Linux e nao ve o localhost).
- Internos dos modulos rc_* (li so a documentacao de estado), tools/aurora_selector_v2.py, baseline/ollama-models.json, dashboard, learning/versions, products/construpilot-fr, config.
- Ignorados no backup (regeneraveis): .venv, .venv-vision, .runtime, logs, library, knowledge/indexes.
- Repos GitHub Finance-aurora e Aurora-marketing (nao relacionados com o motor).

## 5. Backup (verificado)
C:\AuroraAPI\backups\pre-consolidation-20261202\ : code_core, experimental_rc575, learning_knowledge (.tar.gz, integridade gzip OK, SHA256.txt). O ficheiro INVALID_PARTIAL_*.part e uma tentativa interrompida: pode ser apagado.
