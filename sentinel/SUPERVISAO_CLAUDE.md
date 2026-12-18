# Supervisão pelo Claude — procedimento da tarefa agendada

Corre todos os dias às 21h17 (Europe/Paris), antes da janela das 22h, e às 4h47, depois do treino noturno da Aurora: o que for aprovado de madrugada é fundido até às 6h15 e fica em produção, com a bancada verde, antes das 7h.

1. Ler as issues abertas «Sentinela — estado (construpilot)» e «Sentinela — estado (aurora)» em
   `angelocunha95-cell/aurora-core`. Verificar: os dois agentes vivos (atualização com menos de 2 h, par visto há
   menos de 5 min), incidentes abertos, ações repetidas sem sucesso, escalados pela auto-melhoria.
2. Listar os PRs abertos com a etiqueta `aguarda-claude` em `teixeira880-ctrl/constrpilot-pt-CLT`,
   `teixeira880-ctrl/construpilot.fr_1` e `angelocunha95-cell/aurora-core`.
3. Para cada PR, rever o diff contra o traceback do corpo:
   - corrige a causa (não esconde o sintoma: nada de `try/except: pass` genérico, nada de valores inventados);
   - alteração mínima, sem regressão provável noutros caminhos; respeita as regras do ConstruPilot (motores calculam,
     IA só analisa; geometria real; nenhum resultado inventado; paridade .pt/.fr quando o mesmo código existe nos dois);
   - não toca em nada protegido (a política já bloqueia, confirmar).
   Se estiver bem: comentar a razão, retirar `aguarda-claude`, pôr `claude-aprovado`.
   Se não: comentar o que está errado (a Aurora aprende com isto), retirar `aguarda-claude`, pôr `claude-recusado`.
   Em caso de dúvida: recusar.
4. Se um agente estiver parado há mais de 2 h, ou um incidente crítico estiver aberto há mais de 1 h sem ação
   que resulte, enviar um email curto a contact@cmrenov.com com o resumo.
5. Nunca fundir PRs nem fazer deploy: isso é do agente, na janela das 22h, depois da bancada.
6. Terminar com um resumo de 3 linhas: estado dos dois sistemas, PRs aprovados/recusados, o que precisa do Martinho.
