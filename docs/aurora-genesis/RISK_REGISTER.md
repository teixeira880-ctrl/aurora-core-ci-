# Registo de riscos — Genesis

| # | Risco | Probabilidade | Impacto | Mitigação proposta | Dono |
|---|---|---|---|---|---|
| R1 | O código que corre no servidor não é o de nenhum ramo (S1) | confirmado | alto | decidir a fonte de verdade; o servidor passa a ser instalado só a partir de um commit marcado | proprietário + colaborador da produção |
| R2 | Componente não comercial em produção (MMAudio) e modelo principal de licença desconhecida ("qwen4") | confirmado | alto (legal) | aprovação formal de licenças antes de vender; substituir o MMAudio | proprietário |
| R3 | Agente do telemóvel executa ações reais (SMS, chamadas) a partir de texto do modelo | média | alto | modelo de ameaças, confirmação humana obrigatória testada, desligado por defeito na beta pública | executor + Advisor |
| R4 | Dado biométrico (voz do dono) sem base legal documentada | confirmado (a funcionalidade existe) | alto (RGPD) | consentimento explícito, eliminação, avaliação de impacto, parecer jurídico | proprietário |
| R5 | Troca automática noturna de modelos em produção | confirmado | médio | aprovação humana antes da troca; registo versionado | colaborador da produção |
| R6 | Custo de GPU não contabilizado por tarefa (vídeo, 3D, imagem) | confirmado | médio (financeiro) | medir o custo por tarefa e debitar créditos antes de abrir planos | executor |
| R7 | Divergência contínua entre as duas linhas (os colaboradores continuam a fazer commits nos seus ramos) | alta | médio | integrar com frequência no Genesis; conflitos pequenos e documentados | todos |
| R8 | Testes que dependem do ambiente (torch, cv2, servidor ativo) dão falsas falhas e podem esconder falhas reais | confirmado | médio | ambientes de teste reprodutíveis (`ops/lab/setup_lab_runtime.sh`), CI com essas dependências | executor |
| R9 | Afirmações de desempenho dos colaboradores não reproduzidas (ex.: "24/24") | confirmado | médio | regressão real reproduzível em GPU, com protocolo congelado | executor |
| R10 | Superfície de rede da GPU (HTTPS público via Caddy, porteiro) não auditada | desconhecida | alto | auditoria dedicada antes da beta | Advisor |
| R11 | Reasoning Engine e agente de ferramentas sem ganho demonstrado | confirmado | baixo (estão desligados) | mantê-los desligados; nova medição só com conjunto novo | executor |
| R12 | Revisão independente indisponível (Advisor sem identidade confirmada) | confirmado | médio | gates registados como PENDENTES; não declarar aprovações | proprietário |
| R13 | Extras (vídeo, 3D, imagem, web) ignoram a lista de motores da chave e `require_chain` (S10); visão no chat só existe por patch no servidor, fora das proteções (S11) | confirmado | médio | motores próprios em `authz.STEP_RULES`; portar a visão como rota normal | executor |
