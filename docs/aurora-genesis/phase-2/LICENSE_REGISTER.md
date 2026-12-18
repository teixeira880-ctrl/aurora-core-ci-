# Registo de licenças: fase B

## Fonte verificável
O registo verificável já existe e não é duplicado aqui. Esta página acrescenta o que a fase II decidiu.

- Catálogo: `docs/aurora-omega/catalog/` (technologies, sources, `production_manifest.json`).
- SBOM CycloneDX: `docs/aurora-omega/sbom/` (core e lab; Linux e Windows; Python 3.12 e 3.13).
- Barreira automática: `.github/workflows/license-gate.yml`.
- Resultado reproduzido nesta fase:
  - `python3 docs/aurora-omega/tools/catalog_tool.py check` → **245 entradas, 0 erros**;
  - `catalog_tool.py gate --sbom docs/aurora-omega/sbom/aurora-core.cdx.json` → **42 componentes, 0 falhas, 66 avisos**;
  - os 66 avisos incluem 42 "sem aprovação documental": nenhum componente tem aprovação assinada pelo proprietário.
- Base anterior: `docs/universal/AURORA_LICENSE_AUDIT.md`, `docs/aurora-genesis/LICENSING_REGISTER.md` (fase I) e textos em `config/licenses/`.

**Nada foi verificado online nesta fase.** A regra mantém-se: uma licença open source não implica exploração comercial permitida.

## Identificação do "qwen4" (pedido explícito da fase B)
| Campo | Estado |
|---|---|
| Nome no servidor | `qwen4:latest`, 36 GB, modelo principal e de raciocínio |
| Nome declarado pelo colaborador | "Qwen4-35B-A3B" (`producao-gpu/LEIA-ME.md`) |
| Candidato a montante | `Qwen/Qwen4-35B-A3B` no Hugging Face, catalogado a 04/12/2026 (`f3a8ce5`): revisão `849378c8db0d`, pesos **Apache-2.0** (texto obtido), estado `COMMERCIAL_CONDITIONAL` |
| Fornecedor | Qwen (segundo o candidato) |
| Proveniência dos pesos no servidor | **desconhecida**: falta o Modelfile e o sha256 do blob |
| Hash | **por obter** (`PRODUCTION_DRIFT_REPORT.md` §5) |
| Incoerência a resolver | o catálogo regista 56,82 mil milhões de parâmetros nos metadados do Hub, mas o nome diz 35B. Pode incluir o codificador de visão. Não está resolvido |
| Restrições e atribuição | se for o candidato: manter o texto Apache-2.0 e o NOTICE; derivados e redistribuição com condições; proveniência dos dados de treino por avaliar (AI Act) |
| **Decisão** | **BLOQUEADO no perfil comercial** até o hash do blob ligar o `qwen4:latest` a uma revisão oficial e o proprietário aprovar |

## Decisões e estado por componente sensível
| Componente | Licença | Estado comercial | Mecanismo na fase II |
|---|---|---|---|
| qwen4 | ver acima | **BLOQUEADO** | instalação limpa sem `qwen4` até ser identificado (`DEPLOYMENT_PLAN.md`) |
| MMAudio (som dos vídeos) | não comercial (commit `89fb268`) | **BLOQUEADO** | desligado com `AURORA_VIDEO_SOM=0` ou com qualquer perfil que não seja o por omissão. Atenção: o `aurora-video.service` não lê o `aurora.env`, por isso é preciso instalar o drop-in `deploy/video/aurora-video-comercial.conf`. O trabalho fica no repositório |
| pypdfium2 5.15.2 (leitor de PDF do worker) | BSD-3/Apache-2.0 com o PDFium; revisão em `docs/construction-360/licences/REVISAO_PYPDFIUM2.md` | **sem aprovação assinada** (o próprio `requirements.txt` diz "Not approved for commercial use until the owner signs it"); não está no `requirements.txt` da produção | aprovação do proprietário |
| PyMuPDF | AGPL-3.0 ou licença comercial paga | **BLOQUEADO** | `profile.BLOCKED["pymupdf"]`: no perfil comercial `visao_chat._pdf` não usa `fitz` |
| SearXNG / pesquisa web | AGPL-3.0 (serviço separado) | **desligado** (decisão 4) | `AURORA_WEB_SEARCH` ausente; `profile.BLOCKED["web"]` |
| DuckDuckGo (`ddgs`) | biblioteca MIT; **termos de acesso automatizado não verificados** | **desligado** (decisão 5) | `AURORA_WEB_DDG` ausente; `commercial_env_problems` assinala se estiver ligado |
| ECAPA / identificação de voz | Apache-2.0 (a confirmar); dado biométrico (RGPD art. 9.º) | **fora da beta** (decisão 6) | `profile.BLOCKED["voice_id"]` |
| Agente do telemóvel | código próprio | **fora da beta** (decisão 6) | `profile.BLOCKED["agent"]` |
| LibreDWG | GPL-3.0-or-later | `LEGAL_REVIEW_REQUIRED` no catálogo | usado como programa separado; distribuição exige análise GPL |
| Synthesia · Autodesk APS | serviços pagos com termos próprios | exigem contrato | só ativos com credenciais do proprietário |
| Restantes modelos (Qwen2.5-VL, Qwen3, Granite, Mistral, bge-m3) | Apache-2.0 / MIT segundo os cartões | `COMMERCIAL_CONDITIONAL` | falta aprovação documental |

## MMAudio: alternativas a avaliar (proposta, sem decisão)
1. Vídeo sem som (já disponível com `AURORA_VIDEO_SOM=0`).
2. Licença comercial junto dos autores do MMAudio.
3. Um modelo de som com licença compatível, a escolher com a mesma barreira do catálogo antes de qualquer instalação. Nenhum candidato foi verificado nesta fase.

## Ações do proprietário
1. Correr os comandos de leitura do §5 do relatório de divergência, para obter o hash do `qwen4`.
2. Aprovar por escrito, componente a componente, o que entra na beta (campo `approval` do catálogo).
3. Decidir sobre o MMAudio entre as opções 1 a 3.
