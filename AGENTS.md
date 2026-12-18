# Instruções para agentes

- Leia `README.md`, `docs/ARCHITECTURE.md` e o estado do laboratório em `experimental/rc575/AURORA_CURRENT_STATE.md`.
- Faça alterações em ramos próprios. Preserve mudanças de outros agentes e os contratos dos serviços.
- Utilize estado temporário, credenciais efémeras e loopback nos testes. Execute código gerado exclusivamente em WASI. A aplicação em produção e os repositórios antigos ficam fora do ambiente de testes.
- Mantenha credenciais, dados de clientes, pesos, caches, logs e backups fora de Git. Antes de enviar alterações, verifique o conteúdo de todos os commits a publicar e a privacidade do destino.
- Use timeouts, valide as entradas normais do componente e distinga simulação, inferência e verificação por leitura do código.
- Registe comandos, resultados, limitações, versões e critérios pendentes. Para investigação experimental, mantenha atualizados os seis documentos `AURORA_*` do laboratório.
