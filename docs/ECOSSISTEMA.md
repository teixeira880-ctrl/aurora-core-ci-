# Repositórios e integração da Aurora

`aurora-core` é o ponto de entrada para desenvolver e operar o motor de IA da instalação do Acer. A plataforma empresarial já tem um monorepo com identidade, interface, fluxos, operações e aplicações. Os dois projetos devem evoluir com uma fronteira de API. Isso permite reaproveitar os componentes existentes e conservar as bases de dados, migrações e permissões de cada aplicação.

## Mapa confirmado no GitHub

| Repositório | Conteúdo e papel |
|---|---|
| [aurora-core](https://github.com/angelocunha95-cell/aurora-core) | Core, Gateway, Guardian, Supervisor, Dashboard, workers, motores, laboratório e testes do Acer. É a referência operacional deste código. |
| [-Aurora-Autonomous-Platform](https://github.com/angelocunha95-cell/-Aurora-Autonomous-Platform/tree/f0ca6f8507bbeb3baa8c48399ec9387b4d519642) | Monorepo empresarial. Contém `apps/core`, Finance, Marketing, RH, Law, Órbita e o OS nativo experimental. O núcleo empresarial concentra identidades, workflows, registo de capacidades e experiência de utilização. |
| [Aurora](https://github.com/angelocunha95-cell/Aurora/tree/622f9fea115f53c4018a1db0e63a4ad7d86369dd) | Origem histórica de `apps/core`. A árvore do monorepo contém 844 blobs iguais no mesmo caminho relativo e 276 caminhos comuns com conteúdo diferente. Serve de referência para localizar trabalho histórico. |
| [Finance-aurora](https://github.com/angelocunha95-cell/Finance-aurora/tree/3409ea899ea6f39c331b80b02ca59e885e2a33e4) | Origem de `apps/finance`. Há 796 blobs iguais no mesmo caminho relativo e 90 caminhos comuns diferentes. Faturação, contabilidade e tesouraria pertencem ao módulo Finance e ao seu contexto de dados. |
| [Aurora-marketing](https://github.com/angelocunha95-cell/Aurora-marketing/tree/c63f3b7dace4ec5740dad0cea0047460641c91db) | Origem de `apps/marketing`. Há 249 blobs iguais no mesmo caminho relativo e 34 caminhos comuns diferentes. CRM, CDP e campanhas permanecem no módulo Marketing. |
| [Aurora-OS-Native](https://github.com/angelocunha95-cell/Aurora-OS-Native/tree/a7aa63167802518e769e7a332a7a0586817ec072) | Os 78 ficheiros coincidem com `experimental/os-native` no monorepo. O kernel C/ASM é uma experiência congelada e permanece disponível nesse contexto. |
| [RH](https://github.com/angelocunha95-cell/RH/tree/7beb49e14ac97f8fe384180d20b75d1c6abf8f7d) e [Law](https://github.com/angelocunha95-cell/law/tree/08a3691e7ba33fe04c72de0d8cb939ef64b73dcf) | Origens departamentais. O monorepo contém 189 ficheiros iguais de RH e 272 de Law nos mesmos caminhos relativos. |
| [Orbita](https://github.com/angelocunha95-cell/Orbita/tree/53e7800b05b221395fbc5033a479bab9055ee5ec) | O ramo principal separado contém apenas um README. O código de produto está em `apps/orbita` na plataforma empresarial. |
| [Gusto](https://github.com/angelocunha95-cell/Gusto) | Produto de restauração separado. O README descreve uma funcionalidade com a marca Aurora. A referência indica uma aplicação consumidora potencial. |

O inventário partiu de 28 repositórios na conta. Foram comparadas as árvores dos seis repositórios com Aurora no nome e as origens RH, Law e Órbita. Entre os restantes repositórios, a pesquisa nos READMEs disponíveis identificou a referência no Gusto. Dos 19 repositórios desse grupo, 18 devolveram um README pela API. A comparação serve para localizar componentes e duplicados, e não mede a paridade funcional das aplicações empresariais.

## Reaproveitamento com contrato explícito

1. **Cálculo determinístico.** O Gateway mantém a autoridade sobre as operações e os âmbitos. O ensaio `python -B ops/smoke_clone.py` verifica `POST /v1/calculations` com dados sintéticos. Uma chave com `calc` obteve HTTP 200 e `46.224` m³. Uma chave limitada a `chat` obteve HTTP 403. A entrada de teste está na suíte existente do Gateway. Este é um contrato verificável para o primeiro consumidor.
2. **Conversação.** O [provedor Ollama da plataforma](https://github.com/angelocunha95-cell/-Aurora-Autonomous-Platform/blob/f0ca6f8507bbeb3baa8c48399ec9387b4d519642/apps/core/backend/aurora_core/application/intelligence/providers/ollama.py) usa a interface nativa `/api/chat` em loopback. A Unified API usa `/v1/chat/completions`, aliases e autenticação. Um consumidor empresarial necessita de um adaptador explícito no seu registo de provedores. O piloto deverá verificar a seleção do modelo, os erros e o isolamento de credenciais num ambiente próprio.
3. **Documentos, citações e ciência.** O worker e o laboratório do Core mantêm os limites de execução e provas de proveniência. As aplicações empresariais devem consumir capacidades que tenham sido verificadas no ambiente escolhido. Os orquestradores, as migrações e a interface empresarial mantêm o controlo das operações de negócio.

O código, os históricos e os dados permanecem nos projetos de origem. Este registo e o ensaio de contrato permitem preparar um consumidor incremental sem duplicar o monorepo empresarial. Nenhum consumidor externo foi ligado neste ensaio.
