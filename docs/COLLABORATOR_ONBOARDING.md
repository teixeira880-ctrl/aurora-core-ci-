# Integração técnica — Aurora Universal Intelligence

Documento preparado em 8 de dezembro de 2026 para o colaborador `teixeira880-ctrl`.
Proprietário dos repositórios: `angelocunha95-cell` (Ângelo).
Este guia descreve o código observado e um plano de evolução. Não certifica produção nem paridade com plataformas comerciais.

## 1. Acesso e âmbito

A identidade foi confirmada pela pesquisa de colaboradores do GitHub: o email indicado por Ângelo devolveu `teixeira880-ctrl`. A conta é também autora do [PR #3](https://github.com/angelocunha95-cell/aurora-core/pull/3), no ramo `review/auditoria-construction-2026-12-04`.

| Repositório privado | Papel | Situação observada nesta sessão |
| --- | --- | --- |
| [aurora-core](https://github.com/angelocunha95-cell/aurora-core) | Motor local, Unified API, Guardian, workers, laboratório, chat Universal | Colaborador ativo, permissão write, já existente |
| [-Aurora-Autonomous-Platform](https://github.com/angelocunha95-cell/-Aurora-Autonomous-Platform) | Brain empresarial, identidade, interface, workflows e aplicações Aurora | Convite write enviado; aguarda aceitação; ID 350184250 |
| [Aurora](https://github.com/angelocunha95-cell/Aurora) | Origem histórica do núcleo empresarial, ramos e documentação anteriores | Convite write enviado; aguarda aceitação; ID 350184361 |

Os dois novos convites foram confirmados por Ângelo antes do envio. Uma mensagem genérica de sucesso do GitHub não equivale a acesso aceite: as duas linhas apresentavam expressamente Pending Invite.

### Autonomia disponível

Write permite ler e clonar todo o código e histórico do repositório, criar branches, fazer commits/push, propor e rever PRs, gerir issues e releases e colaborar no desenvolvimento de qualquer componente incluído. As regras de branches e revisão continuam aplicáveis. A própria pessoa não pode aprovar o seu PR como revisão independente. Alterações a workflows e operações de Actions dependem também da configuração e dos âmbitos da credencial utilizada; gestão de segredos, acessos e definições administrativas não é concedida por write.

Em repositórios pessoais o GitHub só distingue proprietário e colaboradores. Write é o máximo atribuível a outra pessoa mantendo o proprietário pessoal. Para Admin: organização GitHub, Ângelo como owner da organização e o colaborador com Admin nos repositórios Aurora selecionados. Isso exige uma decisão posterior de transferência; nenhuma organização foi criada e nenhum repositório foi transferido.

Referências oficiais: [permissões pessoais](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/repository-access-and-collaboration/permission-levels-for-a-personal-account-repository), [papéis numa organização](https://docs.github.com/en/organizations/managing-user-access-to-your-organizations-repositories/managing-repository-roles/repository-roles-for-an-organization).

### Repositórios relacionados sem novo acesso separado

`Finance-aurora`, `Aurora-marketing`, `RH`, `law`, `Orbita` e `Aurora-OS-Native` são origens de módulos presentes no monorepo. O acesso ao monorepo abrange as suas cópias e histórico aí integrado, mas não garante acesso aos commits posteriores que só existam nas origens. O OS nativo está documentado como experiência congelada. Não foram enviados convites adicionais para estas origens, para Titan, INFINITY, ConstruPilot, arbitragem ou outros produtos independentes.

Ver [ECOSSISTEMA.md](ECOSSISTEMA.md). A integração deve respeitar as fronteiras de API e de dados; não copiar bases de clientes para o motor.

## 2. Pontos de referência e branches

| Referência observada | Commit | Uso |
| --- | --- | --- |
| `main` | `ac6ce63eefdf0bcf00bd31aa73980d66454ba0aa` | Baseline centralizado; protegido na listagem GitHub |
| `claude/aurora-universal` | `19fbffe15049b438a4260435d5280e7caf7525c8` | Chat Universal em desenvolvimento; conversas persistentes |
| `integration/aurora-unified-1.0` | `a1f65dbc9e1c155d0787c7627415b06880c652fc` | Linha de integração existente |
| `review/auditoria-construction-2026-12-04` | `4b4b53bca287d4d63c923a7b0b39a06d80e76e41` | Trabalho do colaborador e PR #3 |

Também existem ramos de investigação, auditoria, Project Absolute, Construction e Omega. A presença de um ramo não demonstra integração nem release. Antes de iniciar trabalho, executar `git fetch --all --prune`, confirmar os HEADs e comparar diffs. Não fazer merge automático de linhas concorrentes. Este documento foi criado num ramo próprio a partir da main, sem integrar funcionalidades.

## 3. Arquitetura técnica observada

Há duas áreas que devem comunicar por contratos explícitos: motor de inferência local e plataforma empresarial. A nomenclatura Core é usada nas duas; isso não significa que partilhem automaticamente execução, autenticação ou estado.

| Camada | Código / serviço | Responsabilidade e fronteira |
| --- | --- | --- |
| Núcleo local | `server/`, HTTP 127.0.0.1:8000 | API, cálculo, conhecimento, raciocínio, memória histórica, Guardian e Phoenix |
| Unified API | `aurora_unified/`, :8001 | Autorização, aliases, adaptação de APIs, registo de capacidades, ficheiros, tarefas e orquestração |
| Worker | `aurora_unified/worker.py`, :8002 | Documentos, OCR, visão, tabelas, ciência e motores opcionais; token interno |
| Supervisor | `supervisor/`, :8090 | Processos, saúde, recuperação, backups, configuração e administração local |
| Dashboard | `dashboard/` | Interface operacional local; sessão administrativa e proteção de origem/CSRF |
| Inferência | Ollama, :11434 | Modelos locais; pesos fora de Git |
| Engenharia | `engines/ifc/`, `engines/dwg/` | Leitores .NET; inventário não equivale a medição autorizada |
| Investigação | `experimental/rc575/` | WASI, competências, ciência, pesquisa, agentes, Studio e experiências multimédia |
| Chat Universal | `apps/aurora-universal/web/index.html`, `aurora_unified/conversations.py` no ramo Universal | Histórico SQLite por dono, edição por ramificação, regeneração, modos de conversa |
| Plataforma empresarial | monorepo `apps/core` | Brain, Aurora ID, organizações, RBAC, workflows, registo de capacidades, federação, frontend e desktop |
| Domínios empresariais | `apps/finance`, `marketing`, `rh`, `law`, `orbita` | Serviços de domínio independentes, com contextos de dados próprios |

Fluxo local: cliente → Unified → autorização/âmbitos → Core/Guardian/Ollama ou orquestrador/worker → resposta/evidência.
No ramo Universal, a conversa usa o mesmo Core/Guardian; não cria um segundo acesso direto ao modelo.
A plataforma empresarial tem a sua governação e federação. O adaptador para a Unified deve traduzir aliases, erros, identidade e credenciais explicitamente.

O Gateway legado em `gateway/` também usa habitualmente a porta 8001: não o arrancar simultaneamente na mesma porta. Os canais operacionais de desenvolvimento descritos em `channels.py` usam 8100/8101/8102 e estado separado. Preparar um clone independente antes de qualquer ensaio; não executar comandos de ativação da instalação operacional.

## 4. Módulos existentes e objetivos ainda planeados

“Existe” significa código identificado; disponibilidade real requer dependências, saúde e evidência no ambiente de destino.

| Módulo pedido | Evidência / estado observado | Trabalho pendente |
| --- | --- | --- |
| Aurora Core | `server/`, Unified, Supervisor e motores | Consolidação entre branches; validação por ambiente |
| Aurora Brain | monorepo `apps/core`: Brain, identidade/governação, V13–V15 descritos no README | Reproduzir os gates; adaptar ligação ao motor local; AGI não provada |
| Aurora Unified API | Chat, Responses, Messages, embeddings, orquestração, chaves/âmbitos | Paridade de capacidades; streaming de tokens em tempo real |
| Aurora Guardian | `server/v888_guardian.py`; caminho protegido usado pela Unified | Ensaios de carga, cancelamento e políticas no destino |
| Aurora Memory | Memória por dono no worker; memória histórica global no Core; conversas SQLite no ramo Universal | Não expor a memória global como multiutilizador; migrações e recuperação |
| Aurora Model Factory | Manifesto, aliases, Modelfile e laboratório de competências existem | Fábrica completa de treino/fine-tuning de pesos e pipeline de avaliação/publicação não demonstrados |
| Aurora Image | Visão e OCR identificados | Geração/edição generativa de imagem não implementada no registo observado |
| Aurora Cinema | `rc_creative.py` e `rc_video.py`: composição FFmpeg e amostragem de frames | Vídeo generativo, edição temporal e produto público |
| Aurora Voice | `rc_audio.py`, síntese Windows em Creative | Voz comercial integrada; transcrição PT e gravações reais; qualidade e latência |
| Aurora Music | Nenhum motor dedicado demonstrado na árvore inspecionada | Geração/edição musical e avaliação |
| Aurora Code | Geração e verificação de funções/competências em WASI; modos de chat | Projetos completos, manutenção de repositórios e validação independente |
| Aurora Research | Pesquisa lexical com proveniência; módulos de pesquisa no Core | Pesquisa semântica/síntese; política de rede; search.web permanece desligado na Unified |
| Aurora Agents | Agentes e multiagente no laboratório, com âmbitos e etapas limitadas | Delegação comercial, efeitos externos e tarefas longas; acesso externo continua bloqueado por política |
| Aurora 3D | Leitores IFC/DWG e experiências BIM do PR #3 | Geração 3D e pipeline de interpretação/medição validado integralmente |
| Aurora Studio | Protótipo local em `experimental/rc575/studio/` | Integrar conversa, documentos, Creative, modelos e operação pública |
| Aurora Public Platform | Web do ramo Universal, conversas e isolamento por chave; app chat Electron/Capacitor noutro ramo | Identidade comercial unificada, operação pública, quotas, desempenho e multimédia integrados |
| Infraestrutura/testes | `ops/`, `supervisor/`, suites por componente | Gates Windows/Linux/hardware, recuperação, carga e CI reproduzível |

No ramo Universal, os modos auto/fast/reason/code/research/creative são instruções e escolhas sobre os mesmos aliases de modelo. Não são sete modelos próprios. Engineering usa a orquestração determinística.

O registo de capacidades só deve declarar AVAILABLE com probe saudável e ledger de execução real para a versão. Um protótipo em laboratório pode coexistir com UNAVAILABLE na API pública sem contradição.

## 5. Estado de validação e limites

A leitura desta sessão não voltou a executar suites nem benchmarks. Os números abaixo pertencem a relatórios existentes e têm âmbito limitado:

- No ramo Universal, `docs/universal/evidence/e2e_conversations_real_2026-12-08.json` identifica pesos reais, CPU e contentor fora de produção. Regista recuperação de contexto, edição/regeneração, separação entre chaves, persistência após reinício, cancelamento e cálculo de betão 46.224 m³.
- O PR #3 relata 124 testes e ensaios reais de leitores/APS. São declarações e evidências do ramo; não equivalem a validação da main nem foram reproduzidas aqui. Os commits posteriores do ramo podem ultrapassar o resumo original do PR.
- O estado histórico do laboratório documenta ciência, programação, OCR/visão, Creative, identidades e multiagente com diferentes âmbitos de teste. Há ensaios simulados e ensaios reais; não somar todas as contagens como uma única certificação.
- O README empresarial descreve gates de arquitetura, segurança, E2E, privacidade, recuperação e operação. O estado histórico BLOCKED_BY_RUNNER aí referido não foi novamente verificado nesta sessão.
- A main preserva documentação antiga de pendentes; ler também o código e o relatório do commit selecionado antes de concluir que uma capacidade foi implementada ou removida.

## 6. Instalação imediata do motor

Pré-requisitos base: Git, acesso aceite, Python 3.12 e ambiente virtual separado.
Autenticar com a própria conta GitHub, SSH próprio ou credencial pessoal com âmbito restrito. Nunca utilizar o token do proprietário.

```sh
git clone https://github.com/angelocunha95-cell/aurora-core.git
cd aurora-core
git fetch --all --prune
git switch -c dev/teixeira880-onboarding origin/main
python3.12 -m venv .venv
.venv/bin/python -m pip install --upgrade pip==26.3
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -B ops/smoke_clone.py
```

Em Windows/PowerShell, substituir a criação e os comandos Python por:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip==26.3
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -B ops\smoke_clone.py
```

O smoke de clone usa serviços em loopback, portas/estado temporários e não necessita de pesos nem credenciais do Acer. Se falhar, guardar comando, versão e erro; não contornar removendo autenticação.

Para trabalhar no chat Universal, criar outro ramo a partir de `origin/claude/aurora-universal`, comparar os ficheiros de instruções e confirmar o commit antes de instalar. Não misturar o ambiente operacional com este checkout.

### Dependências opcionais e ambiente

Base versionada: FastAPI, HTTPX, NumPy, Pillow, psutil, Pydantic, pypdf, rank-bm25 e Uvicorn, com pins em `requirements.txt`.
`requirements-lab.txt` acrescenta PDFium, Wasmtime, Playwright, ReportLab e OpenCV; instalar apenas quando necessário.

Para IFC/DWG: .NET SDK 10 e `dotnet build engines/ifc/ifc.csproj` / `dotnet build engines/dwg/dwg.csproj`.
OCR exige Tesseract e dados de idioma; browser tests precisam de Chromium compatível.
WASI exige Python WebAssembly provisionado separadamente no caminho e com o SHA-256 de `models/manifest.json`; Wasmtime Python 51.0.0.
Creative precisa de FFmpeg e, no fluxo histórico, de vozes Windows. Verificar licenças de binários, codecs e vozes antes de distribuir.

Windows: `python -m supervisor.service` a partir do ambiente virtual; abrir http://127.0.0.1:8090/. Fazer a configuração inicial com o código produzido na instalação própria, sem o publicar.
Linux de laboratório: definir `AUA_SECRET_BACKEND=testfile` e `AUA_SECRET_DIR` para pasta privada 0700, conforme INSTALLATION.md. Não usar esse backend experimental como pressuposto de produção.
Arranque independente do Core: `python -m uvicorn server.main:app --host 127.0.0.1 --port 8000`, após provisionar `AURORA_API_KEY` localmente.
Estado e logs de desenvolvimento têm de usar diretórios novos; consultar `config.py` do commit para os nomes e valores efetivos.

### Instalação empresarial

Clonar o monorepo depois de aceitar o convite. Ler o README de cada app antes de executar; não aplicar o requirements do motor ao monorepo.
O mapa documentado usa FastAPI + SQLAlchemy/PostgreSQL no Core/Finance, FastAPI + MongoDB em Marketing/RH/Law, React 19/Vite em vários frontends e Electron/Vite em Órbita. Instalação, migrações e testes devem seguir os manifests do módulo no ramo escolhido.
Não ligar serviços a bases existentes nem executar migrações de produção para o onboarding.

## 7. Modelos e hardware

O manifesto de modelos é um inventário do Acer, não uma garantia de instalação no PC do colaborador.

| Papel | Tag observada | Tamanho aproximado dos pesos |
| --- | --- | --- |
| `aurora-fast` | `granite3.3:2b` | 1.55 GB |
| `aurora-pro` | `qwen3:4b-instruct-2507-q4_K_M` | 2.50 GB |
| `aurora-embed-m3` | `bge-m3:latest` | 1.16 GB |
| Visão | `qwen3-vl:4b-instruct-q4_K_M` | 3.34 GB |
| Código experimental | `qwen2.5-coder:7b` | 4.68 GB |

Existem outros modelos opcionais no manifesto. Instalar Ollama oficial, manter :11434 em loopback, fazer `ollama pull <tag>`, verificar com `ollama list` e comparar os digests antes de reproduzir benchmarks. Aliases podem exigir configuração/Modelfile; não assumir que o nome da API já existe em Ollama.

Não foi encontrado um mínimo de hardware certificado. Para planear desenvolvimento, 16 GB de RAM e SSD são uma estimativa inicial para modelos pequenos; 32 GB dão mais margem para serviços e visão. A memória de execução excede o tamanho dos pesos e depende do contexto e concorrência. CPU pode servir ensaios, com latência a medir; GPU é opcional para o smoke e não foi provisionada. Não comprar hardware ou contratar GPU sem decisão própria.

## 8. Testes e evidência

Executar primeiro o smoke, depois as suites dos componentes alterados:

```sh
python -B ops/smoke_clone.py
python -B aurora_unified/tests/test_buffered_sse.py
python -B -m unittest discover -s experimental/rc575 -p 'test_rc_multiagent.py' -v
```

No ramo Universal existe `aurora_unified/tests/test_conversations.py`; ler o harness e confirmar dependências/isolamento antes de executar. `ops/e2e_conversations_real.py` exige modelos e configuração local; não o correr com chaves operacionais.
Para o laboratório completo, o guia prevê executar unittest a partir de `experimental/rc575`, com runtime WASI previamente verificado.
Harnesses históricos podem ter caminhos absolutos ou pressupor contentores; adaptar num ramo próprio e preservar a finalidade dos testes.

Cada entrega deve identificar commit, sistema, versões, comandos, código de saída, resultados, dados sintéticos e limitações. Separar LEITURA, SIMULAÇÃO, EXECUÇÃO REAL e HISTÓRICO. Não declarar produção pronta com base apenas num teste unitário.

## 9. Fable Advisor + Sonnet Executor

Este é o protocolo de trabalho pedido por Ângelo. Os nomes dependem da disponibilidade da conta/ferramenta; não constituem motores já implementados na Aurora.

1. Fable Advisor lê instruções, arquitetura, contratos e evidência, identifica riscos e escreve critérios de aceitação e plano.
2. Sonnet Executor verifica o plano no código e implementa em ramo próprio, com testes relevantes e alterações pequenas.
3. Sonnet entrega diff, comandos, resultados e limitações ao Advisor.
4. Fable revê de forma independente a correção, o isolamento, a compatibilidade e o que realmente ficou provado.
5. Sonnet corrige achados, repete os testes afetados e abre PR com problema, alteração e validação.
6. Merge segue as proteções GitHub. Revisão pelo próprio autor ou por outra sessão da mesma conta não deve ser apresentada como aprovação humana independente.

Não atribuir acesso da conta do proprietário a Claude, Fable ou Sonnet. Cada integração utiliza a conta autorizada do colaborador e apenas os repositórios necessários. Sem uma ferramenta/modelo disponível, registar a limitação e manter os mesmos papéis de execução e revisão.

## 10. Regras de colaboração e credenciais

- Trabalhar em branches `feat/<autor>/<tema>`, `fix/<autor>/<tema>`, `research/<autor>/<tema>` ou `docs/<autor>/<tema>`; nomes sugeridos, não novas proteções configuradas.
- Preservar alterações e históricos de outros colaboradores. Sem force-push sobre ramos partilhados.
- Ler AGENTS.md, CLAUDE.md, ARCHITECTURE.md e o estado atual do laboratório. Instruções adicionais no ramo/módulo têm de ser lidas antes da alteração.
- Código gerado executa em WASI no fluxo experimental. Testes em loopback, estado temporário e dados sintéticos.
- Chaves, passwords, tokens, bases de clientes, pesos, caches, logs e backups ficam fora de Git. Não reutilizar as credenciais do Acer nem dados de clientes da ConstruPilot.
- Novas credenciais técnicas devem ser individuais por pessoa/serviço, com âmbitos mínimos, ambiente de desenvolvimento, validade, revogação e registo de operações. O registo pode guardar ID, responsável, âmbito e prazo; nunca o valor secreto.
- Nenhuma credencial de fornecedor, cloud, APS ou runtime foi criada ou partilhada nesta sessão. O acesso ao código permite começar pelo smoke sem esses serviços.
- Não desativar proteções, publicar repositórios, contratar serviços ou transferir propriedade. Acesso ao GitHub não concede acesso aos computadores, servidores, faturação nem contas de fornecedores.

## 11. Roadmap proposto e gates

Este roadmap organiza o objetivo Universal; não declara entregas já concluídas.

| Etapa | Entrega | Gate de aceitação |
| --- | --- | --- |
| 0 — Base partilhada | Aceitar convites, ambiente próprio, mapa de branches/contratos | Clone + smoke reproduzível e zero dependência de segredos do proprietário |
| 1 — Chat | Consolidar conversas, ramificação, cancelamento, uploads e experiência | E2E multiutilizador, persistência/recuperação, latência e qualidade medidas |
| 2 — Inteligência | Memória isolada, pesquisa com fontes, código verificado e agentes | Casos inéditos, proveniência, revogação e execução controlada |
| 3 — Multimédia | Imagem, voz PT, vídeo, música e 3D por adaptadores explícitos | Motor real por modalidade, limites, custos e licenças validados; estados honestos na UI |
| 4 — Model Factory | Datasets, avaliações, registo de versões, treino opcional e rollback | Qualidade comparada com baseline e avaliação independente; nenhum ganho presumido |
| 5 — Plataforma pública | Identidade, quotas, privacidade, observabilidade e operação | Carga, segurança, recuperação e isolamento demonstrados no ambiente de destino |
| 6 — Integração empresarial | Contratos entre Brain e motor, Studio e domínios | E2E por tenant, sem duplicar autoridade nem misturar dados |

Começar por uma contribuição pequena no motor ou no ramo Universal. A primeira tarefa recomendada é reproduzir o smoke e os testes de conversas num clone independente, reportar diferenças e abrir um PR focado. O colaborador pode investigar e desenvolver todos os módulos abrangidos; a integração e ativação operacional continuam sujeitas aos contratos e gates.

## 12. Leituras de referência

- [Arquitetura](ARCHITECTURE.md), [instalação](INSTALLATION.md), [ecossistema](ECOSSISTEMA.md), [centralização](CENTRALIZACAO.md).
- [Instruções para agentes](../AGENTS.md), [Claude](../CLAUDE.md), [manifesto de modelos](../models/manifest.json).
- [Estado histórico do laboratório](../experimental/rc575/AURORA_CURRENT_STATE.md).
- [Código de conversas no commit observado](https://github.com/angelocunha95-cell/aurora-core/blob/19fbffe15049b438a4260435d5280e7caf7525c8/aurora_unified/conversations.py).
- [Evidência do chat Universal](https://github.com/angelocunha95-cell/aurora-core/blob/19fbffe15049b438a4260435d5280e7caf7525c8/docs/universal/evidence/e2e_conversations_real_2026-12-08.json).
- [Core empresarial](https://github.com/angelocunha95-cell/-Aurora-Autonomous-Platform/blob/main/apps/core/README.md).

Este documento é um mapa técnico do material inspecionado, não uma auditoria integral de todas as linhas ou do histórico dos três repositórios.
