# Arquitetura e limites conhecidos

| Componente | Código | Interface habitual |
|---|---|---|
| Core, Guardian, Phoenix e cálculo | `server/` | HTTP loopback 8000 |
| Unified API, autenticação e orquestração | `aurora_unified/` | HTTP loopback 8001 |
| Worker de documentos, tabelas, ciência e visão | `aurora_unified/worker.py`, `experimental/rc575/` | HTTP loopback 8002 com token interno |
| Supervisor, administração e Dashboard | `supervisor/`, `dashboard/` | HTTP loopback 8090 |
| Leitores IFC e DWG | `engines/ifc/`, `engines/dwg/` | executáveis .NET locais |
| Ollama | instalação externa | HTTP loopback 11434 |
| Gateway histórico | `gateway/` | implementação alternativa, com porta habitual 8001 |

O Supervisor gere processos, sondagens, recuperação e configuração. O Gateway valida chaves e âmbitos, encaminha operações para o Core e delega tarefas no worker. O Guardian aplica os controlos do Core. As rotas administrativas usam uma sessão e validação de origem e CSRF. O túnel opcional tem como destino o Gateway. O estado, as chaves do Gateway, as auditorias e os dados de execução são locais.

## Limites por verificar

- Uma rota, um leitor ou um modelo presente no código pode estar indisponível sem dependências e sem configuração. Consulte a listagem de capacidades do Gateway e os relatórios existentes de validação.
- O arranque, o tabuleiro, a tarefa agendada e a proteção de segredos nativa estão orientados para Windows. Há suporte de desenvolvimento em Linux e caminhos dependentes de instalações históricas. A validação desta importação executa em Windows.
- O código de alguns testes em `aurora_unified/tests/` usa `/home/claude`, `/tmp` ou contentores de teste. A reprodução automática desta importação usa um conjunto portátil e dados isolados.
- `ops/integrity_manifest.sha256` corresponde a este snapshot. `ops/integrity_container.sha256` fica preservado como registo histórico de outra distribuição.
- O seletor histórico em `tools/` requer o catálogo local de schemas e um modelo de embeddings. O cache de vetores é recriado quando esses pré-requisitos estão disponíveis.
- O artefacto Python WASI é provisionado à parte e verificado por hash. O estado da integração experimental está nos documentos `AURORA_*`.
- A produção autónoma completa de projetos e a validação de Aurora 1.0 continuam em curso. O ensaio de clone não certifica Cloudflare, inferência, instalações comerciais ou paridade integral entre sistemas.
