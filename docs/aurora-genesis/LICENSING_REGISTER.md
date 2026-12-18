# Registo de licenças — componentes novos da linha de produção

O registo base continua em `docs/universal/AURORA_LICENSE_AUDIT.md` (linha de inteligência) e no catálogo de licenças (`claude/omega-registries`). Este ficheiro acrescenta os componentes que chegaram com a linha de produção.

A coluna **Fonte** distingue o que o colaborador declarou no commit do que o executor sabe e ainda **tem de confirmar no repositório oficial**. Nenhuma licença foi verificada online nesta ronda.

| Componente | Uso | Licença | Fonte | Uso comercial |
|---|---|---|---|---|
| MMAudio (som dos vídeos) | `deploy/video` | não comercial | declarado no commit `89fb268` | **BLOQUEADO**: retirar ou substituir antes de qualquer venda |
| Synthesia | avatar falante | serviço pago com termos próprios | `c8c4aff` | exige contrato e autorização do proprietário |
| Autodesk APS | RVT/RFA | termos comerciais da Autodesk | `aps_md.py` | exige verificação dos termos e da conta |
| LibreDWG | DWG → DXF | GPL-3.0-or-later (conhecimento do executor) | a confirmar | usado como programa separado (WebAssembly/Node); a distribuição junto do produto exige análise GPL |
| SearXNG | pesquisa web | AGPL-3.0 (conhecimento do executor) | a confirmar | serviço separado; a AGPL aplica-se se for modificado e oferecido em rede |
| ddgs (DuckDuckGo) | recurso da pesquisa | biblioteca MIT, a confirmar; **os termos de uso do DuckDuckGo para acesso automatizado não foram verificados** | a confirmar | desligado no Genesis |
| Wan 2.2 TI2V-5B | vídeo | Apache-2.0 (conhecimento do executor) | a confirmar | provável sim |
| Z-Image-Turbo | imagem | Apache-2.0 | declarado no commit `7181204` | a confirmar |
| TRELLIS · TripoSG · MoGe-2 | 3D | MIT | declarado nos commits `0fce9d6` e `d2ddb31` | a confirmar os pesos de cada modelo |
| Whisper (large-v3-turbo, medium) | STT | MIT | conhecimento do executor | provável sim |
| Piper (código) · vozes pt_PT/fr/es/en | TTS | MIT (código); **as vozes têm licenças próprias** | a confirmar voz a voz | a confirmar |
| StyleTTS2 + voz "Sofia" | voz própria | MIT; voz declarada como domínio público | declarado no commit `300c829` | a confirmar a origem do áudio |
| SpeechBrain ECAPA | identificação vocal | Apache-2.0 (conhecimento do executor) | a confirmar | a licença permite, mas o RGPD é que condiciona (dado biométrico) |
| Qwen2.5-VL-7B | visão | Apache-2.0 (conhecimento do executor) | a confirmar | provável sim |
| deepseek-r1:32b (destilado Qwen) | raciocínio (instalado) | MIT (conhecimento do executor) | a confirmar | provável sim |
| **"qwen4" / Qwen4-35B-A3B** | modelo principal em produção | **desconhecida**: o executor não consegue identificar este modelo nem a sua licença | `producao-gpu/MODELOS.txt` | **BLOQUEADO** até se identificar a origem e a licença |
| AMALIA-9B | candidato pt-PT | desconhecida aqui | `c9aad86` | a confirmar |
| Aya Dataset · OASST2 | treino | Apache-2.0 | declarado no commit `8d37624` | a confirmar |
| jsPDF (app) | PDF no aparelho | MIT (conhecimento do executor) | a confirmar | provável sim |

Ação pedida ao proprietário: uma aprovação formal de licenças, por componente, antes de qualquer beta paga.
