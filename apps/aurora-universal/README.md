# Aurora Universal — cliente web (experimental)

Cliente de chat novo sobre as rotas `/v1/conversations` do Gateway Unified. Não substitui `apps/aurora-chat`, que continua inalterado.

## Estado

- Verificado em Chromium, em desktop e a 390 px, com inferência real em CPU. Evidência em `docs/universal/evidence/ui_universal_{dark,light}_2026-12-09.json` (temas escuro e claro).
- A verificação usou **uma ponte injetada** (`window.auroraNative`), como fazem as shells Electron e Capacitor.
- **Num browser normal não funciona contra o Gateway**: pela inspeção do código, o Gateway não envia cabeçalhos CORS (não há `CORSMiddleware`); isto não foi confirmado com um pedido real. Para usar o cliente é preciso uma de duas coisas:
  - uma shell nativa que exponha `window.auroraNative.request`;
  - uma decisão explícita de CORS no Gateway. Essa decisão ainda não foi tomada.
- **Streaming de tokens:** o cliente mostra o texto à medida que chega quando o transporte oferece `requestStream(method, url, headers, body, onEvent, signal)`. O `fetch` do browser oferece-o; uma ponte nativa só o oferece se o implementar.
  - Sem esse método, o cliente usa uma tarefa em segundo plano e a resposta chega completa. O rodapé diz qual dos dois casos está ativo.
  - Parar a geração fecha o stream. O texto parcial fica guardado como "interrompida — fora do contexto" e não entra no contexto seguinte.
  - Verificado apenas com uma ponte de teste em Node (`STREAM=1`), nos dois temas: `docs/universal/evidence/ui_stream_{dark,light}_2026-12-09.json`. Ainda não existe ponte Electron/Capacitor com streaming.

## Reproduzir a verificação

`ops/dev/ui_universal_check.py` arranca uma pilha descartável (Core, Gateway, worker) e corre `ui_universal_check.mjs` com Playwright.
Precisa do runtime de desenvolvimento `ops/dev/ollama_llamacpp_adapter.py` em `127.0.0.1:11434`, carregado com pesos GGUF.
