# Aurora Genesis — Relatório da Fase I para o CEO

Data: 11/12/2026. Ramo de trabalho: `integration/aurora-genesis-1.0` (isolado; o `main` e os ramos dos colaboradores não foram tocados).

## 1. O que já tínhamos?
Duas linhas de trabalho grandes, que se separaram a 8 de dezembro e nunca tinham sido juntadas:
- **A linha de produção** (colaborador teixeira880-ctrl). É a Aurora que está a correr numa GPU alugada (Scaleway), com:
  - app para Android, Windows e web;
  - voz, imagens, vídeos e modelos 3D;
  - leitura de DWG;
  - um agente que opera o telemóvel.
- **A linha de inteligência e segurança.** Inclui:
  - contas e conversas com histórico;
  - respostas progressivas;
  - correções de segurança;
  - avaliação rigorosa dos modelos;
  - execução de código isolada;
  - os motores de construção 360.

O ramo principal (`main`) está parado desde 3 de dezembro.

## 2. O que foi aproveitado?
Tudo. Os 19 ramos do repositório estão agora contidos num único ramo. Nenhum commit de nenhum colaborador foi apagado ou reescrito.

## 3. O que foi melhorado?
- Dentro das funções de vídeo, imagem, web e agente do telemóvel, o modelo de IA usado passou a respeitar a lista de modelos de cada chave. Antes, uma chave sem nenhum modelo de chat autorizado conseguia pedir um vídeo; agora é recusada, e há um teste que o prova.
- Os modelos de "raciocínio" e de "contexto longo" da produção ficaram também sujeitos a essa lista.
- **Ainda não está feito:** estas funções não respeitam a lista de *motores* de cada chave (S10). A visão no chat existe só no servidor, aplicada por um patch, e não passa pelas proteções (S11).

## 4. O que foi corrigido?
- **Quota diária.** Dois pedidos simultâneos podiam ultrapassar a quota diária. Estava documentado e por corrigir. Foi corrigido e há um teste que o prova.
- **Testes desatualizados.** Dois testes não acompanhavam o código da produção e falhavam. Foram corrigidos.
- **Recusas de autorização engolidas.** Nos extras, uma recusa 403 era tratada como erro comum e o pedido seguia (um vídeo chegava a ser gerado). Também existe no ramo de produção, que não alterei: fica como ação para o colaborador. Corrigido no Genesis, com teste.
- **Pedidos de 3D por `/v1/tasks`.** A integração tinha passado a recusá-los; foi corrigido, com teste.
- **Pesquisa na internet.** A produção liga-a; a instrução que recebi é mantê-la desligada. São duas instruções em conflito. Na versão integrada fica desligada até decidir. Se a versão integrada for instalada tal como está, a pesquisa fica desligada, salvo se `AURORA_WEB_SEARCH=1` for definido. A produção atual não foi alterada.

## 5. O que foi desenvolvido de novo?
- A versão integrada (Genesis).
- O teste da quota.
- Os interruptores da pesquisa web.
- Os 23 documentos desta pasta.

## 6. O que funciona realmente?
**Verificado aqui (testes automáticos, sem modelo de IA):** cerca de 1 000 testes. As únicas falhas são de ambiente (OpenCV, torch, servidor ativo) ou testes intermitentes já explicados. Incluem:
- 554 da plataforma Unified;
- 91 dos motores de construção;
- 31 dos extras;
- o Gate B;
- o ensaio de clone.

**Verificado com IA real, em CPU e com um modelo pequeno, no ramo de inteligência antes desta integração (não repetido no Genesis):** conversação, cálculo de betão, memória e avaliações. **Nesta ronda não correu nenhuma inferência real.**

**Declarado pelo colaborador e não reproduzido por mim:** tudo o que exige a GPU (vídeo, imagem, voz, 3D, modelo principal).

## 7. O que ainda não funciona?
- Registo público de utilizadores, recuperação de password e MFA.
- Pagamentos, planos e faturação.
- Edição de imagens.
- iOS.
- Backups testados e monitorização.
- O "motor de raciocínio" experimental: foi medido e não melhorou o suficiente; fica desligado.

## 8. O que está bloqueado?
- **O código que corre no servidor não é exatamente o de nenhum ramo.** É preciso decidir qual é a versão oficial.
- **Licenças:**
  - o som dos vídeos (MMAudio) é **só para uso não comercial**;
  - o modelo principal ("qwen4") tem origem e licença que não consegui identificar.

  Ambos impedem vender o serviço sem resolução.
- **Funcionalidades com risco legal ou de segurança:**
  - reconhecimento da voz do dono (dado biométrico);
  - agente que envia SMS e faz chamadas.

## 9. O que falta fazer?
Os passos estão em `IMPROVEMENT_PLAN.md`, por esta ordem:
1. versão oficial do servidor;
2. licenças;
3. custos por tarefa;
4. segurança do agente do telemóvel;
5. um só sistema de escolha de modelo;
6. testes com IA real na GPU.

## 10. Quanto poderá custar?
Ainda não sei, e não vou inventar valores. O custo por conversa, imagem ou vídeo tem de ser medido na GPU (o método está em `INFRASTRUCTURE_PLAN.md`). Os cenários de 500 €, 2 500 € e 10 000 € por mês só podem ser preenchidos depois dessa medição.

## 11. Quais são os riscos?
Os principais estão descritos em `RISK_REGISTER.md` (13 riscos):
- versão do servidor incerta;
- licenças;
- dados biométricos;
- agente com ações reais;
- custos de GPU não contabilizados.

## 12. Podemos avançar para a fase seguinte?
**Sim para a Fase II (unificação), mas só depois de três decisões suas:**
- qual é a versão oficial do servidor;
- as licenças (MMAudio e "qwen4");
- se a pesquisa web fica ligada.

**Não para qualquer beta pública.** Nenhum dos gates está fechado e a revisão independente está pendente.

## Tabela por funcionalidade
| FUNCIONALIDADE | ESTADO ANTERIOR | ESTADO ATUAL | EVIDÊNCIA | PRÓXIMO PASSO |
|---|---|---|---|---|
| Conversação e histórico | separados em duas linhas | integrados num só ramo; testes OK | regressão `af89250` | regressão com IA real na GPU |
| Segurança das permissões | só na linha de inteligência | lista de modelos aplicada também dentro de vídeo, imagem, web e agente; lista de motores ainda não | `af89250` (teste falha sem a correção) | S10, S11; revisão independente |
| Quota diária | podia ser ultrapassada | corrigida | teste novo (falha sem a correção) | revisão independente |
| Pesquisa na internet | ligada na produção (instruções em conflito) | desligada por defeito na versão integrada | `ops/test_extras` | decisão do proprietário |
| Vídeo, imagem, voz, 3D | só na produção | integrados; não verificados por mim | commits do colaborador | medir na GPU; resolver licenças |
| Motores de construção | em ramos separados | integrados; 91 + 554 testes OK | regressão | manter |
| Motor de raciocínio | experimental | experimental, desligado (medição rejeitou) | `ops/bench/reason` | não ativar |
| Contas públicas e pagamentos | inexistentes | inexistentes | — | Fase IV / VII |
