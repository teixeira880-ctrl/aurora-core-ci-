# Veredicto final: gates da fase II

## Quem reviu e como
Revisão feita por um agente revisor só de leitura, com o papel de Advisor/auditor:
- **Âmbito:** incidiu sobre `22e7fc7` e não tomou as conclusões do executor como prova.
- **O que fez:**
  - correu a regressão completa e repetiu a execução "a vermelho" em `ee1a5ba`;
  - testou mutações, retirando cada proteção para ver se os testes falhavam;
  - correu sondas próprias e repetiu o ensaio de rollback e a barreira de licenças.
- **Relatório:** `evidence/REVISAO_INDEPENDENTE_F2_22e7fc7.md`, tal como foi entregue, sem a linha de identificação do modelo.

**Classificação, segundo a regra do proprietário:** a identidade do Advisor tem de ser confirmada; se não for possível, a revisão é classificada como não independente.
- Há duas evidências:
  - o modelo pedido pelo executor ao lançar o agente;
  - a declaração do próprio agente.
- Nenhuma das duas é uma confirmação verificável por terceiros, e o revisor foi lançado pelo próprio executor.
- **A revisão fica classificada como NÃO INDEPENDENTE.** Tem valor técnico (encontrou defeitos reais, depois corrigidos) mas não substitui uma revisão humana ou externa (R17).

As correções posteriores a `22e7fc7` foram **verificadas de novo pelo mesmo revisor** em `acf7323` (`evidence/REVISAO_F2_RECHECK_acf7323.md`):
- todas se confirmam;
- não há defeitos novos;
- a mesma classificação aplica-se: **não independente**.

As referências a REVIEW_PENDING abaixo ficam resolvidas por essa verificação, mas só ao nível desta revisão não independente.

## Gates
| Gate | Requisitos | Veredicto do revisor (`22e7fc7`) | Depois das correções (`7505fc5`, sem nova revisão) |
|---|---|---|---|
| P2-A Reprodutibilidade da produção | divergência, inventário, planos, rollback ensaiado | **CONDITIONAL GO**: 0 ficheiros só no servidor e rollback 6/6 reproduzidos. Falta o inventário ao vivo; a contagem estava errada (F2-D12) | F2-D12 corrigido (42 ficheiros diferentes). Continua condicional ao inventário ao vivo |
| P2-B Licenças | SBOM, registo verificável, `qwen4`, MMAudio | **CONDITIONAL GO** para o registo; **NO-GO** para uso comercial | MMAudio segue o perfil (F2-D10), **efetivo só com o drop-in do serviço de vídeo**. `qwen4` por identificar; 42 componentes sem aprovação |
| P2-C Autorização central | S10, S11, recusas antes de efeitos | **S10 GO** · **S11 NO-GO** (F2-D1: ficheiros no chat com visão sem scope) | F2-D1 corrigido e F2-T1 fechado (`evidence/d1_red_22e7fc7.txt`): **GO ao nível do código** na nova verificação do revisor (simulado) |
| P2-D Visão e multimodal | visão nativa; 18 capacidades separadas | **CONDITIONAL GO** (só código; nenhuma capacidade falsamente marcada como verificada) | F2-D9 corrigido (`evidence/review2_red_22e7fc7.txt`). Nenhuma capacidade verificada de ponta a ponta |
| P2-E Pesquisa web | proteções, desligada por omissão | **CONDITIONAL GO** para continuar desligada · **NO-GO** para ligar (F2-D5, D6, D7) | F2-D5 e F2-D6 corrigidos só na documentação; a PII (F2-D5, média) continua aberta no código; F2-D7 aberto. Continua NO-GO para ligar |
| P2-F Produto comercial | contas, planos, pagamentos, apps | **NO-GO** | sem mudança |
| P2-G Capacidade | 1/10/50/100/500 utilizadores | **NO-GO** (nada medido) | sem mudança |
| P2-H Avaliação de modelos | exames congelados, aprovação humana | **NO-GO** (só plano; a regra de promoção dependia de F2-D2–D4) | F2-D2–D4 corrigidos (REVIEW_PENDING) (`evidence/noturno_d2_d4_red_22e7fc7.txt`). Continua NO-GO: nenhuma avaliação corrida |
| P2-I Segurança, privacidade, resiliência | auditoria, RGPD, AI Act, recuperação | **CONDITIONAL GO** | F2-D1, D2, D8 e D10 corrigidos (REVIEW_PENDING). Faltam restauro testado, monitorização, eliminação e exportação de conta, e marcação de conteúdo gerado |

## Decisões globais
- **A fase II como referência oficial (decisão 1): CONDITIONAL GO.**
  - Segundo o revisor, é uma melhoria estrita sobre `ee1a5ba` e não perde nenhuma função do servidor.
  - As duas condições que ele impôs (F2-D1 e F2-D2) estão cumpridas, segundo a sua nova verificação.
- **Beta pública: NO-GO.** Motivos:
  - nenhuma capacidade foi verificada com inferência real;
  - a capacidade e o custo não foram medidos;
  - o modelo principal não tem licença identificada;
  - faltam funções de conta exigidas pelo RGPD;
  - a produção ainda corre o código anterior à fase II, com o S10, o S11 e a troca automática de modelo em aberto.
- **Nenhuma falha foi convertida em teste ignorado.** O único teste instável (`ops/fase0`) teve a causa encontrada e o teste foi reforçado.

## O que desbloqueia o próximo passo (decisões do proprietário)
1. Autorizar os comandos só de leitura no servidor (`PRODUCTION_DRIFT_REPORT.md` §5). Fecham o inventário e o `qwen4`.
2. Parar já o `aurora-noturno.timer` no servidor (R2).
3. Autorizar uma máquina GPU de ensaio, com custo, para a verificação real e os testes de capacidade.
4. Aprovar as licenças componente a componente e decidir sobre o MMAudio.
5. Pedir uma revisão humana ou externa da fase II, que conta como independente, incluindo as correções posteriores a `22e7fc7`.
