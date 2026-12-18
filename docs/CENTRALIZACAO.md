# Auditoria da centralização

## Origem e âmbito

A árvore operacional veio de `C:\AuroraAPI`, versão `0.9.0-rc0.1`, com Unified Gateway `0.3.1`. O ponto de partida local era `c5fdb08`. Foram recolhidos os ficheiros versionados e os ficheiros novos visíveis na árvore de trabalho, incluindo as alterações locais ainda fora de commit. O inventário foi comparado novamente com o Acer antes do envio e manteve os mesmos hashes. O worktree experimental `C:\AuroraLab` constitui uma linha separada de desenvolvimento. O histórico local permanece no Acer.

O snapshot preserva o Core, Guardian, Gateway atual e legado, Supervisor, Dashboard, workers, motores Python e .NET, orquestração, testes, documentação, scripts de operação e o laboratório presente nessa árvore. A configuração de arranque publicada usa um caminho relativo, o manifesto de integridade operacional foi atualizado e um teste SSE passou a libertar o ficheiro de log no Windows. A instalação de um clone usa `pypdf 7.2.0` e `pip 26.3`.

Ficaram de fora os dados de execução e de clientes, credenciais, configurações de utilizador, manifesto gerado pela instalação do Acer, pesos, caches, ambientes virtuais, binários de compilação, logs e backups. Também foram excluídas 18 cópias históricas com extensão `.bak` e o cache de embeddings do seletor. O código que gera esse cache está presente. O runtime WASI é provisionado por separado com verificação de hash.

## Revisão de segurança

O Gitleaks detetou dois literais sintéticos de testes e um SHA-256 de inventário. Os valores selecionados do estado local e as credenciais disponíveis no Windows Credential Manager foram comparados com a cópia sem os mostrar. As coincidências do estado eram nomes internos de testes e do Dashboard, não credenciais. A revisão incluiu formatos de chaves, JWT, IBAN e metadados das fixtures binárias. O Git remoto começou com um commit raiz isolado.

A auditoria de dependências sinalizou `pypdf 5.9.0` e o `pip` inicial do ambiente de verificação. Após instalar as versões atualizadas, o `pip-audit` não reportou vulnerabilidades conhecidas nos pacotes do ambiente testado.

## Validação de reprodução

O clone privado vindo do GitHub foi comparado com a árvore publicada. No Windows, o ensaio local confirmou o arranque dos quatro serviços, a autorização do Gateway, o isolamento administrativo e a rejeição de pedidos ao worker sem token. A suíte SSE passou 12 testes. O laboratório presente na instalação passou 101 testes com o runtime WASI de hash verificado. Os motores IFC e DWG compilaram em .NET 10. Foram também verificados os ficheiros de dados e a sintaxe dos scripts PowerShell, sem executar operações de instalação ou atualização no Acer.

A documentação inclui a configuração para Linux. Esta centralização validou a reprodução em Windows com estado temporário. Inferência, túnel externo e instalação Linux ficam fora dos ensaios de reprodução desta entrega.
