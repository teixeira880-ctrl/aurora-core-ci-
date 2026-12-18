# Funcionalidades em falta (pedidas na missão Genesis)

| Área | Falta | Notas |
|---|---|---|
| Contas | registo público, verificação de email, recuperação de password, MFA, gestão de dispositivos, eliminação e exportação de conta, organizações e equipas, ecrã de login | existe a API de contas e sessões (`accounts.py`) |
| Comercial | planos, subscrições, pagamentos, faturação, créditos multimédia, painel comercial | não há modelo económico medido |
| Contabilidade | custo de GPU por tarefa (vídeo, 3D, imagem, voz) | só tokens e pedidos |
| Imagem | edição real (inpainting, mudança de fundo, objetos) | só geração nova |
| Voz | conversa em tempo real com interrupção natural (full-duplex) | existe o modo mãos-livres por turnos |
| Plataformas | iOS; API pública documentada e versionada para terceiros | — |
| Ecossistema | contratos de API versionados por produto (ConstruPilot, Finance, Infinity, ...) | só existem chaves por aparelho e o tenant delegado |
| Operação | backups testados, restauro testado, monitorização com alertas, plano de recuperação de desastres | sem evidência |
| Avaliação | benchmark multimodal; benchmark de pt-PT/FR congelado; medição de energia e VRAM; custo por pedido | `INTELLIGENCE_BENCHMARK.md` e `MULTIMODAL_BENCHMARK.md` |
| Beta | mecanismos de feedback com consentimento, flags por funcionalidade para desligar em produção, retorno a versões anteriores testado | `PUBLIC_BETA_PLAN.md` |

## Encontrado nesta ronda
- **Visão no chat no Genesis:** existe só no servidor, por patch (`ops/visao/aplicar_visao.py`), e o patch aborta no `app.py` do Genesis. Tem de ser portada como rota normal antes de um deploy do Genesis (S11).
