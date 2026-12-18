# Funcionalidades existentes (integradas no Genesis)

A lista completa, com o estado e a evidência de cada linha, está em `CAPABILITY_MATRIX.md`. Resumo por grau de confiança:

**Com testes automáticos a passar neste contentor (IMPLEMENTED ou melhor):**
- Gateway com F01/F03, quotas, limites e Guardian.
- Conversas (histórico, edição, regeneração, cancelamento, pesquisa).
- Streaming (rota própria).
- Contas (API).
- Memória por dono.
- Leitores de ficheiros, IFC e APS (simulado).
- Motores ConstruPilot, C360 e tiling.
- Betão com validação de unidades.
- Matemática exata.
- Execução de código isolada (Linux e WASI, não ligada ao produto).
- Pesquisa web (desligada por defeito).
- Exame fase 0 e estatística (McNemar/Holm).
- Porteiro (lógica).

**Com inferência real observada pelo executor (CPU, runtime de desenvolvimento):**
- Conversação.
- Streaming.
- Betão.
- Memória (1 facto).
- Bancos de avaliação (GSM8K, ARC, MMLU, HumanEval, MBPP).
- Reasoning Engine e agente (medidos; sem ganho).

**Declaradas pelo colaborador da produção, a correr na GPU Scaleway, não reproduzidas aqui:**
- Modelo principal "qwen4" com contexto de 64k.
- Visão.
- Imagem (Z-Image).
- Vídeo (Wan 2.2 + MMAudio + Synthesia).
- Voz (Whisper + Piper + ECAPA).
- 3D (TRELLIS, TripoSG, MoGe-2).
- DWG local.
- App Android/Windows/web 1.19.0, com criação de Word/Excel/PDF no aparelho.
- Agente do telemóvel.
- Ciclo noturno de destilação.
- Regressão de 24 casos pelo gateway.
