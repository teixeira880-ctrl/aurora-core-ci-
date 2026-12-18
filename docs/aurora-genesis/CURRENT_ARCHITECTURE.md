# Arquitetura atual (Genesis = produção + inteligência)

```
App (Android · Windows NSIS · web 1.19.0, apps/aurora-chat)
   │ HTTPS (Caddy na GPU)          porteiro (deploy/porteiro): liga/desliga a GPU Scaleway ou RunPod
   ▼
Gateway aurora_unified/app.py ── Guard: chave/sessão (accounts) → F01 limites de falha → scope → quotas/limites/concorrência
   │                                      (sem TOCTOU) → corpo → F03 modelo/motor da chave
   ├── conversas (conversations.py, SQLite por dono), streaming /v1/core/chat/stream
   ├── /v1/aurora/run → _orchestrate (voz: STT → … → TTS)
   │        ├── extras.maybe (fora do caminho medido): vídeo · 3D · imagem · web (desligada) · agente do telemóvel
   │        └── _prepare_run (F03: cadeia autorizada) → orchestrator.execute: motores determinísticos (betão, ciência,
   │             ConstruPilot, C360, leitores de ficheiros, APS, DWG) + LLM só para ler ou redigir
   ├── worker (worker.py): memória, visão, OCR, code.run (sandbox, desligado)
   └── Core (server/main.py) + Guardian → Ollama: qwen4 (pro/raciocínio), aurora-4b (rápido), qwen2.5vl (visão), bge-m3
Serviços GPU separados (deploy/*): vídeo (Wan 2.2, MMAudio, Synthesia), imagem (Z-Image), voz (Piper), vozid (ECAPA), trellis/foto3d
Ciclo noturno (ops/noturno): motores como professores → destilação/LoRA → exame → troca automática se não houver regressão
```

Pontos fortes:
- Política de "o LLM lê ou redige, os números vêm de motores determinísticos", com abstenção.
- Autorização negada por defeito.
- Serviços multimédia em processos separados.

Pontos fracos:
- Duas formas de escolher o modelo (router medido e heurística da produção).
- Extras fora da contabilidade.
- Fonte de verdade do servidor ambígua.
- Uma só GPU como ponto único de falha.
