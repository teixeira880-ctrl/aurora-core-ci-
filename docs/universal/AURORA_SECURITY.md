# Segurança — conversas (este ramo)

- **Isolamento:**
  - cada linha guarda `owner`, e todas as consultas o filtram;
  - para outro dono, a resposta é a mesma de um id inexistente (404 `not_found`);
  - `parent_id` e `leaf_id` só aceitam mensagens da própria conversa (testado: B não consegue enxertar uma mensagem de A).
- **Permissões:** as rotas exigem o âmbito `chat`. O modo Engenharia exige também `orchestrate`. Uma chave limitada a certos modelos ou motores não os contorna através dos modos (testado).
- **Quotas:** as respostas contam para os limites diários e mensais de tokens, tanto as síncronas como as em segundo plano (testado).
- **Entradas:** limites de tamanho (mensagem 32 000 caracteres, instruções 4 000, título 120, pesquisa 200); a pesquisa escapa `%` e `_`; modos numa lista fechada.
- **Eliminação:** `DELETE` remove a conversa e as mensagens; o SQLite usa `secure_delete=ON`. Não há cópias de segurança deste ficheiro nesta linha.
- **Cliente:** escapa todo o conteúdo antes de o formatar; não usa `eval`; CSP restritiva; a chave fica na ponte nativa (DPAPI no Electron) ou no `localStorage` do navegador. **No navegador, isso é um risco** se a página tiver XSS.
- **Não feito:**
  - contas de utilizador;
  - cifra do ficheiro em repouso;
  - retenção configurável;
  - testes ofensivos (fuzzing das rotas novas);
  - auditoria de acessibilidade.
