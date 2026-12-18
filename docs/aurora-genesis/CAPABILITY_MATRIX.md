# Matriz de capacidades — Aurora Genesis (`integration/aurora-genesis-1.0`)

## Classes de evidência
- **VERIFIED_REAL**: execução ou inferência real **observada pelo executor**, com evidência gravada.
- **IMPLEMENTED**: o código existe e os testes do repositório passam neste contentor, sem inferência real.
- **PARTIALLY_VERIFIED**: declarado por um colaborador num commit ("regressão 24/24", "instalado: teste passou"), **não reproduzido aqui**.
- **SIMULATED**: verificado só com stubs ou modelos falsos.
- **EXPERIMENTAL**: desligado por defeito ou rejeitado por medição.
- **BLOCKED**: depende de uma decisão, licença ou recurso que falta.
- **MISSING**: não existe.
- **DEPRECATED**: substituído.

"Testes OK" referem-se sempre à regressão do Genesis em 11/12/2026 (ver `CHECKPOINT.md`). Nada nesta matriz está pronto para lançamento público.

| Área | Capacidade | Estado | Linha / ficheiros | Evidência |
|---|---|---|---|---|
| Conversação | Chat via Gateway → Core/Guardian → Ollama | PARTIALLY_VERIFIED (GPU, colaborador) · VERIFIED_REAL em CPU em `claude/aurora-intelligence`, não repetido no Genesis | `aurora_unified/app.py`, `server/` | produção: `bbbf1bc` "regressão 24/24"; inteligência: `docs/universal/evidence/e2e_conversations_real_2026-12-08.json` |
| Conversação | Histórico, edição, regeneração, cancelamento, pesquisa de conversas | VERIFIED_REAL em CPU em `claude/aurora-intelligence`, não repetido no Genesis · IMPLEMENTED no Genesis | `conversations.py` | `docs/universal/AURORA_CAPABILITY_MATRIX.md`; testes Unified 551 OK |
| Conversação | Streaming de tokens | IMPLEMENTED (rota própria) · VERIFIED_REAL em CPU com runtime de desenvolvimento, em `claude/aurora-intelligence`, não repetido no Genesis | `/v1/core/chat/stream` | `docs/universal/evidence/e2e_stream_real_2026-12-09.json`. Não medido em GPU |
| Conversação | Modelos híbridos (rápido / pro / raciocínio / contexto longo) | PARTIALLY_VERIFIED | `config.modelo_resposta`, `MODELOS.txt` | produção `976d617`, `1c10868`, `ef39113`. No Genesis passam pela autorização F03 (`authz.UPSTREAM_ALIAS`) |
| Conversação | Português de Portugal, FR, ES, EN | PARTIALLY_VERIFIED | app 1.4.0+, gateway | produção `68c46db`, `1327067`; sem benchmark linguístico congelado |
| Imagem | Geração (Z-Image-Turbo, local) | PARTIALLY_VERIFIED | `deploy/imagem`, `extras.gerar_imagem` | `7181204`; sem teste reprodutível aqui (exige GPU) |
| Imagem | Compreensão / OCR (qwen2.5vl, Tesseract multilíngue) | IMPLEMENTED + PARTIALLY_VERIFIED | `visao_chat.py`, `extras.image`, `experimental/rc575/rc_ocr.py` | `ops/test_image_fallback` 3 OK; lab OCR OK; produção `a86f785` |
| Imagem | Visão no chat (imagem anexada a uma conversa) | **MISSING no Genesis**; existe só no servidor, aplicada por patch (S11) | `ops/visao/aplicar_visao.py` (o patch aborta no `app.py` do Genesis) | portar como rota normal com F03 e Guardian |
| Imagem | Edição de imagens / mudança de fundo | MISSING (só "refazer" com novo prompt) | — | — |
| Vídeo | Texto/imagem para vídeo (Wan 2.2 TI2V-5B), troços de 5 s, progresso | PARTIALLY_VERIFIED | `deploy/video`, `extras.gerar_video` | `96472a9`, `02464a2` |
| Vídeo | Som (MMAudio) | BLOCKED comercialmente | `deploy/video` | o próprio commit `89fb268` diz "uso não comercial" |
| Vídeo | Avatar falante (Synthesia) | BLOCKED (serviço pago externo; envia texto do utilizador) | `deploy/video/servico_video.py` | `c8c4aff`; só ativo com chave em `/etc/aurora/synthesia.key` |
| Vídeo | Análise de vídeo enviado | PARTIALLY_VERIFIED | `extras.video` | `ops/test_extras` (scope) |
| Voz | STT (Whisper; large-v3-turbo em GPU no servidor) | PARTIALLY_VERIFIED | `extras.voice_in` | `c86447c`; a GPU-Whisper existe só na cópia do servidor (ver conflitos) |
| Voz | TTS (Piper pt_PT/FR/ES/EN) · voz própria StyleTTS2 | PARTIALLY_VERIFIED · EXPERIMENTAL | `deploy/voz`, `ops/voz_styletts2` | `32daaca`, `300c829` |
| Voz | Identificação do dono (ECAPA) | PARTIALLY_VERIFIED · BLOCKED para o público (dado biométrico, exige consentimento e base legal) | `deploy/vozid` | `1a665d2` |
| 3D | Imagem → 3D (TRELLIS / TripoSG), foto 3D de cenas (MoGe-2) | PARTIALLY_VERIFIED | `deploy/trellis`, `deploy/foto3d`, `extras.model3d` | `0fce9d6`, `d2ddb31`; `ops/test_extras` (caminhos) |
| Documentos | Leitura PDF/DOCX/XLSX/CSV/JSON/XML/imagens | IMPLEMENTED | `file_readers.py` | `ops/test_file_readers` 15 OK |
| Documentos | IFC (leitor e exportação IFC4) | IMPLEMENTED | C360 `plans.ifc` | Unified 551 OK; `docs/construction-360/plans/IFC_DWG_PDF.md` |
| Documentos | DWG local (LibreDWG → DXF) | PARTIALLY_VERIFIED · licença a confirmar | `dwg_libredwg.py` | `a7fd1b3` (DWG 2004–2018 lidos, 2000/R14 não) |
| Documentos | RVT/RFA via Autodesk APS | IMPLEMENTED · envia ficheiros a um serviço externo | `aps_md.py` | `ops/test_aps_md` 15 OK (simulado) |
| Documentos | Criar Word/Excel/DXF/ZIP/PDF no aparelho | PARTIALLY_VERIFIED | `apps/aurora-chat` web 1.19.0 | `4c520c3` "Excel por ACAO confirmado com o Qwen4" |
| Documentos | Gerador DOCX/XLSX/PPTX no servidor | IMPLEMENTED (motor, sem rota) | `office_writer.py` | testes Unified |
| Engenharia | Motores ConstruPilot (`cp_engines`), escadas, modo BTP | IMPLEMENTED | `cp_engines/`, `ops/test_construction_engines` | 91 + 15 (pytest) + 19 OK |
| Engenharia | Motores Construction 360 (medições, revestimentos, alvenaria, cobertura, tiling) | IMPLEMENTED | `aurora_unified/c360_*.py`, `masonry.py`, `measurement_rules.py`, `tiling*.py` | Unified 551 OK |
| Engenharia | Betão com validação de unidades e plausibilidade (F02) | IMPLEMENTED · VERIFIED_REAL em CPU em `claude/aurora-intelligence`, não repetido no Genesis | `calc_inputs.py`, `orchestrator.s_concrete` | `docs/universal` e2e `engineering_has_46.224` |
| Raciocínio | Matemática exata (`exactmath`) | IMPLEMENTED | `exactmath.py`, `exactlane.py` | testes Unified |
| Raciocínio | Reasoning Engine | EXPERIMENTAL (teste primário **rejeitado**) | `aurora_unified/reasoning/` | `ops/bench/reason/PROTOCOL.md`, `docs/universal/evidence/reason/heldout/` |
| Programação | Execução isolada de código (Linux namespaces; WASI) | IMPLEMENTED, não ligada ao produto | `code_exec.py`, `ops/sandbox_wasi/` | RealSandbox 7/7 Linux e 7/7 WASI (`docs/universal/evidence/regress_d72c98c/`) |
| Pesquisa | Web (SearXNG local; recurso ao DuckDuckGo) | IMPLEMENTED · **desligada por defeito no Genesis** | `extras.web` | `ops/test_extras` 31 OK (incl. `WebFlags`) |
| Memória | Memória por dono (worker), memória semântica bge-m3 (desligada) | IMPLEMENTED · VERIFIED_REAL e2e (1 facto) em `claude/aurora-intelligence`, não repetido no Genesis | `worker`, `semantic_recall.py` | `docs/universal/evidence/memory/` |
| Contas | Contas e sessões (scrypt, isolamento, F03 por conta) | IMPLEMENTED (API) | `accounts.py` | `test_accounts` 17 OK; sem registo público, email, MFA nem UI |
| Agentes | Agente de ferramentas determinísticas | EXPERIMENTAL (held-out não superior) | `agent.py` | `docs/universal/evidence/agent/` |
| Agentes | Agente do telemóvel (acessibilidade: tocar, escrever, SMS, chamadas) | PARTIALLY_VERIFIED · alto risco | `apps/aurora-chat` Android | `c2b93c3`, `9f7db32`, `d55679e` |
| Aprendizagem | Ciclo noturno (destilação, LoRA, troca automática se não houver regressão) | EXPERIMENTAL · conflito com a regra "sem alterações autónomas a modelos de produção" | `ops/noturno/ciclo_noturno.sh`, `ops/treino_factual` | `174d13b`, `d77ec49` |
| Aprendizagem | Treino Aurora-27B (LoRA/QLoRA, Aya + OASST2) | EXPERIMENTAL (preparado) | `ops/cerebro`, ramo `cerebro-qwen38` | `df08f58`, `8d37624` |
| Segurança | Guardian, F01 (limites de falhas de autenticação), F03 (autorização por passo/modelo), quotas | IMPLEMENTED | `server/`, `authlimit.py`, `authz.py`, `app.Guard` | Gate B 94/94, 10/10, 14/14; Unified 551 OK |
| Plataformas | Android (APK), Windows (instalador NSIS), web | PARTIALLY_VERIFIED | `apps/aurora-chat` | `f631a67`, `6aac750` |
| Plataformas | iOS | MISSING | — | — |
| Comercial | Planos, subscrições, pagamentos, faturação | MISSING | — | — |
| Operação | Porteiro (liga/desliga GPU Scaleway/RunPod por inatividade) | PARTIALLY_VERIFIED | `deploy/porteiro` | `97ada07`; pytest `deploy/porteiro` incluído nos 18 OK |
| Operação | Backups testados, monitorização, plano de recuperação | MISSING (sem evidência de teste de restauro) | — | — |
