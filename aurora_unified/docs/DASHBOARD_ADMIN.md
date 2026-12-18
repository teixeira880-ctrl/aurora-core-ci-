# Dashboard administrativa — gestão de chaves e monitorização (2026-12-02)

Uma única Aurora, uma única dashboard (`dashboard/index.html`, http://127.0.0.1:8000), uma única API. Nada novo foi criado: o router admin vive no **núcleo** (`server/admin_api.py`), a base de chaves é a mesma (`aurora_unified/data/keys.json`), o gateway aplica o que lá estiver.

## Segurança
- `/admin/api/*` só existe no núcleo (8000). O gateway (8001, o único que o túnel pode expor) responde 404/401 a qualquer caminho admin; uma chave de cliente nunca abre o admin.
- Cada pedido: peer loopback + `Host` loopback + **sem** cabeçalhos de proxy/Cloudflare (`CF-*`, `X-Forwarded-*`, `Forwarded`, `Via`…) → senão 403.
- Autenticação: a chave administrativa já existente do núcleo (nada novo guardado) → cookie de sessão HttpOnly, SameSite=Strict, Path=/admin (memória do servidor; 2 h inativo / 12 h); 5 falhas/5 min bloqueiam.
- Alterações: token CSRF + `Origin` obrigatório (loopback) + `Sec-Fetch-Site` same-origin. Revogar/rodar/cancelar exigem `confirm=<id da chave>`; a UI pede para escrever o ID.
- Chaves: `chavedatuaaurora_` + 288 bits; só hash SHA-256 + metadados; chave completa só na resposta de criação/rotação. `cpk_` continuam válidas. Revogada = irreversível (não reativa, edita ou roda).
- Registo de uso (`data/usage/*.jsonl`) e auditoria (`data/admin_audit.jsonl`): só metadados (ID da chave, endpoint, estado, latência, modelo, motores, nº de tokens). Nunca chaves, prompts, respostas ou documentos.
- Laboratório: usa uma chave interna (`dashboard-lab`) criada em memória no núcleo, rodada a cada arranque; lista branca de endpoints.

## Funcionalidades
Chaves: criar (nome, cliente, descrição, modelos, motores, permissões por endpoint, pedidos/min, pedidos/dia, tokens/dia, tokens/mês, concorrência, validade, tenants), editar, suspender/reativar, revogar, rodar com período de transição (imediata/1 h/24 h/7 d), histórico, pesquisa/filtro, cancelar tarefas da chave, "Copiar configuração de integração" (URL base, modelos, endpoints, env, Python/TypeScript/cURL, permissões, limites; marcador `<CHAVE_API>` depois da criação).
Monitorização (dados reais): pedidos em tempo real, ConstruPilot (chaves com cliente/nome "construpilot"), consumo por cliente, histórico 14 dias, latência média/P95, erros/recusados, túnel Cloudflare (processo + endereço via `--metrics`; avisa se aponta ao 8000), CPU/RAM/disco/GPU/VRAM (`nvidia-smi`, Ollama `/api/ps`), modelos instalados/ativos, motores (registo de capacidades), Guardian/filas, versão oficial, benchmarks e relatório de testes. Laboratório: chat, cálculo, documentos/imagens, orquestrador.

## Aplicação pelo gateway (pedido seguinte, sem reinício)
estado (suspensa/revogada/expirada), permissões, modelos, motores, pedidos/min, concorrência. **Limites diários/mensais**: contadores reconstruídos dos ficheiros de uso, por isso persistem. Tokens são contados *após* a resposta: um pedido pode ultrapassar o limite uma vez. Dia/mês em UTC.

## Só após o reinício coordenado
O gateway em execução (0.3.0 antigo) não tem a aplicação de limites diários/mensais, modelos/motores, registo de uso, batimento nem cancelamento remoto. A dashboard avisa ("gateway anterior…"). Suspender/revogar/expirar/permissões já funcionam sem reinício porque o gateway antigo lê `keys.json` em cada pedido — **mas** o gateway antigo só entende o prefixo `cpk_`: chaves `chavedatuaaurora_` só autenticam depois do reinício do gateway. Não revogar a chave atual da ConstruPilot.

## Limitações conhecidas
- Restrição de modelos aplica-se aos endpoints de chat/embeddings; chamadas internas do orquestrador usam os modelos por omissão.
- Endereço do túnel só visível com `cloudflared --metrics 127.0.0.1:20241`.
- Primeiro erro 404 de `/favicon.ico` no navegador é preexistente.
- Testado só no contentor Linux (Ollama simulado). Windows: por validar.

Testes: `tests/admin_keys_test.py` (94), `admin_persist_test.py` (10, após reinício), `dashboard_ui_test.py` (20, Chrome real).
