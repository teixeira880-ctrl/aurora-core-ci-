# Relatório do Advisor

**Configuração.** O executor correu como o modelo configurado na sessão. O utilizador ativou o Advisor com `/advisor`. O Advisor recebe automaticamente todo o histórico da sessão e devolve recomendações. **Não executa código nem escreve no repositório.** Nenhuma consulta foi simulada.

## Consultas efetuadas

O registo da sessão mostra **quatro** consultas. As três primeiras ocorreram às 20:05, 20:22 e 20:36 UTC de 2026-12-03; a quarta é a revisão final. O texto das respostas fica **cifrado** no registo (`advisor_redacted_result`), pelo que não pode ser citado aqui. O que se segue é o registo do executor sobre o que mudou por causa de cada consulta, e não uma transcrição.

### Consultas 1 a 3 (abordagem, a meio e checkpoint de arquitetura, segurança e cálculo)

A atribuição exata de cada ponto a uma das três consultas não é recuperável. **Alterações aplicadas por recomendação do Advisor:**
- As linhas `concurrency_1/8/32` correspondem a 4, 32 e 128 pedidos. A atribuição dos 503 à lane é feita por leitura de código.
- No erro de unidade, só o ponto cego da função `grounded()` foi demonstrado diretamente. O caso de ponta a ponta é **simulado**, porque o stub devolveu 18.
- Os routers v8x passam a ser descritos como "não expostos pelo Gateway", e não como código morto.
- O problema dos segredos em Linux bloqueia o caminho via Supervisor, e não o Core, o Gateway nem o worker.
- O DWG sintético prova autoconsistência da biblioteca, não interoperabilidade.
- O Guardian também valida o envelope da resposta.
- O worker tem motores exatos de tabela e de ciência, mas nenhum mede IFC/DWG.
- Verificar a ancoragem de "0,18 m". Foi feito em `evidence/grounding_018m.txt`: 18 (correto) e 0.18 (÷100) ancoram.
- Corrigir F01 procurando primeiro a chave. Limitar por IP não serve, porque por trás do cloudflared tudo chega de loopback.

### Consulta 4 (revisão final dos entregáveis)

**Bloqueios identificados e corrigidos:**
- Supervisor passou a "50/52 em Linux com stubs; Windows N/V" (antes "funcional em Windows").
- Erro ÷100 com "0,18 m", que antes estava como ×100. A leitura 18 está correta. `thickness_cm=0` ancora mas é rejeitado (400). O caso só foi demonstrado ao nível da função.
- Contagem de vetores uniformizada: 6/6 válidos exatos, 10 inválidos com 400 e 1 implausível (5000 cm) aceite.
- Débito: o valor de rps incluía 503, pelo que foi reformulado em `10`.
- F01: o lockout é EXEC em loopback; a exposição pela Internet depende do túnel (N/V).
- Roadmap com todos os campos de P0 a P4.
- F03 passou a P1-9 (era P0-3), coerente com `FINDINGS.md`.
- Este relatório deixou de reconstruir o conteúdo das consultas.
- Mapa das 25 áreas acrescentado em `01`; integrações empresariais marcadas como não auditadas.
- Custos anuais e TCO por patamar em `10`; opção híbrida orçamentada em `08`.
- Investimento em `00` alinhado com `09`.
- TCO de compra em `08` recalculado (18–27 k€ + reparações).
- Data da tabela de preços da API indicada (2026-11-03).
- Contagens do inventário tiradas da base `ac6ce63`.

**Verificações executadas por sugestão do Advisor:**
- `git diff --stat ac6ce63..HEAD -- . ':!docs/audit'`: vazio. O código de produção não foi alterado.
- `git rev-parse HEAD FETCH_HEAD`: o push foi confirmado.
