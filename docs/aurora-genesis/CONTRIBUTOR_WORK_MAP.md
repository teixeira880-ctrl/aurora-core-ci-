# Mapa do trabalho dos colaboradores

Nos commits integrados, o autor é quase sempre "Claude": 418 dos commits entre `main` e o Genesis, mais 3 de `angelocunha95-cell` e os commits de integração "executor". Por isso **a autoria não se deduz pelo nome do commit**. A identificação abaixo usa os autores dos PRs no GitHub e a linhagem dos ramos.

| Linha | Responsável (autor do PR / ramo) | Ramos | O que trouxe | Estado no Genesis |
|---|---|---|---|---|
| Produção, multimédia e engenharia | teixeira880-ctrl (PR #3, PR #5) | `review/auditoria-construction-2026-12-04`, `producao/2026-12-11`, `claude/cerebro-qwen38` | leitores de ficheiros, APS, motores ConstruPilot, modo BTP, app Android/Windows/web 1.19.0, GPU Scaleway/RunPod, porteiro, voz (Whisper, Piper, ECAPA, StyleTTS2), vídeo (Wan 2.2, MMAudio, Synthesia), imagem (Z-Image), 3D (TRELLIS, TripoSG, MoGe-2), DWG local, visão, agente do telemóvel, híbrido de modelos, ciclo noturno, treino Aurora-27B, exame fase 0 | integrado (primeiro pai = produção) |
| Inteligência generalista, segurança e avaliação | angelocunha95-cell (PRs #1, #2, #4) com o executor desta sessão | `claude/aurora-intelligence`, `claude/aurora-universal`, `claude/integration-prs`, `claude/gate-b-closure`, `engineering/project-absolute-phase2`, `audit/project-absolute` | F01/F02/F03, Gate B, contas, conversas, streaming, router medido, memória semântica, bancos de avaliação congelados, sandbox Linux/WASI, Reasoning Engine (rejeitado), design system, documentação universal | integrado |
| Construção 360 / Omega | angelocunha95-cell (PR #2) | `claude/zealous-hawking-hiq6uw`, `claude/construction-360`, `claude/omega-*` | taxonomia e motores C360, medições, alvenaria, coberturas, tiling gen 2, registos de modelos e licenças, IFC4 | integrado |
| Laboratório | angelocunha95-cell | `research/kaggle-lab`, `experimental/rc575` | ferramentas de laboratório Kaggle isoladas | integrado (só documentos novos) |
| Integração unificada | angelocunha95-cell | `integration/aurora-unified-1.0`, `docs/collaborator-onboarding-2026-12-08` | gates de integração, onboarding | integrado |

Os commits dos colaboradores foram todos preservados pelos merges.
