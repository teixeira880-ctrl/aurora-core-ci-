# Registo de riscos: fase II

Escala: probabilidade e impacto, de B (baixo) a A (alto).

| Id | Risco | P | I | Estado | Mitigação / dono |
|---|---|---|---|---|---|
| R1 | Produção diverge do Git; S10 e S11 continuam abertos **em produção** | A | A | aberto | migração segundo `DEPLOYMENT_PLAN.md`; proprietário |
| R2 | O ciclo noturno do servidor troca o modelo principal sem aprovação (decisão 7) | A | A | corrigido no repositório (repõe sempre a anterior; promoção manual ligada à impressão da candidata; para antes de trocar se faltar `decisao.sh`); **aberto no servidor** | parar `aurora-noturno.timer`; proprietário |
| R3 | Modelo principal `qwen4` de origem e licença por confirmar | A | A | bloqueado | hash do blob; aprovação |
| R4 | MMAudio não comercial | A | M | mitigado no código; **efetivo só com o drop-in do serviço de vídeo instalado** (o serviço não lê o `aurora.env`) | decisão sobre alternativa |
| R5 | Biometria de voz sem base legal para o público | M | A | mitigado (bloqueada no perfil comercial) | AIPD antes de qualquer uso público |
| R6 | Agente do telemóvel com ações no aparelho | M | A | mitigado (bloqueado no perfil comercial) | fora da beta |
| R7 | Pesquisa web: fuga de dados, injeção, termos do DuckDuckGo | M | M | mitigado (desligada; módulo com proteções e testes) | aprovação antes de ligar |
| R8 | Nenhuma capacidade multimodal verificada de ponta a ponta nesta fase | A | A | aberto | máquina de ensaio autorizada |
| R9 | Capacidade e custo por utilizador desconhecidos | A | A | aberto | fase G |
| R10 | Estado por processo (quotas, limites) impede escalar horizontalmente | M | M | aberto (F1-P1) | armazenamento partilhado |
| R11 | Falta de cópias de segurança testadas e de monitorização | M | A | aberto | plano de recuperação com ensaio de restauro |
| R12 | RGPD: eliminação e exportação global da conta em falta; sem política de retenção | M | A | aberto | `COMMERCIAL_READINESS.md` passo 1 |
| R13 | AI Act: conteúdo gerado sem marcação | M | M | aberto | marcar imagem, vídeo e voz gerados |
| R14 | Plano do orquestrador e execução com limites de contexto diferentes (F1-D2) | M | M | aberto | alinhar com teste |
| R15 | Vídeo acessível sem chave pelo URL (F1-V1) | B | B | aceite com justificação | limite por IP na frente |
| R16 | Rollback para `bbbf1bc` perde a proteção S10 | M | M | documentado | só fazer rollback para versões da fase II |
| R17 | Revisão independente lançada pelo próprio executor | M | M | declarado | revisão humana ou externa antes do lançamento |
| R18 | Teste instável `ops/fase0/test_exame` | B | B | **corrigido** (falso positivo estatístico; ver `MODEL_EVALUATION.md`) | — |
| R19 | `ops/regressao/trocar_r3.sh` trocava a `aurora-4b` sem a aprovação da decisão 7 | B | M | **corrigido na fase III**: repõe sempre a anterior e deixa PENDENTE_APROVACAO (`ops/noturno/test_aprovacao`, 9 testes) | — |
