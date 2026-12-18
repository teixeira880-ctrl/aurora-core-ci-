# Proposta: streaming real de tokens (Fase 1)

Estado: IMPLEMENTADA no ramo `claude/aurora-universal` (commits 4fc8ae3 e bd8fa47 e o seguinte, do cliente), classificada como PARTIAL. Antes do código, foi revista pela ferramenta Advisor. Muda o Core e o Guardian, por isso exige também a revisão do proprietário antes de ir para o Acer.

## Situação atual (verificada no código)

- `server/main.py`:
  - a rota `/v1/chat/completions` recusa `stream: true` com o erro 400 "Streaming not available yet";
  - `run_inference` força `stream=False` antes de chamar o Ollama.
- `server/v888_guardian.py`:
  - o envelope acumula a resposta inteira antes de a enviar;
  - valida o início, o corpo, o tamanho (`MAX_RESPONSE`) e o fim da resposta;
  - quando o cliente desliga, cancela o pedido ao motor.
- Gateway:
  - `chat_sse.py` envia SSE com um único bloco (`buffered-sse`);
  - `conversations.py` guarda a resposta quando ela fica completa.
- A ponte Electron (`aurora:request`) só devolve respostas completas.

## Opções

| Opção | Descrição | Decisão |
|---|---|---|
| A | Streaming de ponta a ponta: Ollama → Core → Guardian → Gateway → cliente | **Proposta** |
| B | O Gateway fala diretamente com o Ollama | Rejeitada: contorna o Guardian, que faz o controlo de admissão, os limites e o cancelamento |
| C | Simular streaming, cortando uma resposta já completa | Rejeitada: seria um resultado simulado apresentado como real |

## Desenho da opção A

### 1. Core

- Novo `run_inference_stream(payload, model)`, que chama `POST /v1/chat/completions` do Ollama com:
  - `stream: true`;
  - `stream_options: {include_usage: true}`, se a versão instalada o suportar; caso contrário, os tokens finais vêm de uma estimativa marcada como tal.
- Usa o mesmo semáforo de capacidade e os mesmos aliases de modelo.
- A rota `/v1/chat/completions` aceita `stream: true` e devolve `text/event-stream` com os blocos no formato OpenAI (`data: {...}` e, no fim, `data: [DONE]`).
- `stream: false` mantém exatamente o comportamento atual.

### 2. Guardian

Nova via de streaming, usada só quando o pedido traz `stream: true`. A via atual não muda.

Garantias da via de streaming:
- mantém o lugar na fila durante todo o stream;
- valida cada linha `data:`: tem de ser JSON com `choices[].delta`;
- limita o tamanho de cada bloco e o total (`MAX_RESPONSE`);
- impõe um prazo total e um prazo entre tokens;
- se o cliente desligar, cancela a tarefa e fecha a ligação ao Ollama;
- se houver um erro a meio do stream, envia um evento de erro e fecha o stream;
- aplica as mesmas métricas: aceites, recusados, cancelados e expirados.

### 3. Gateway

- `core_client.stream(...)`: iterador assíncrono sobre o SSE do Core. Ao fechar, fecha a ligação ao Core, o que cancela a geração.
- `POST /v1/conversations/{id}/messages` e `.../regenerate` aceitam `stream: true` e devolvem SSE com eventos tipados:
  - `message.start`: os ids das mensagens do utilizador e do assistente;
  - `message.delta`: um bloco de texto;
  - `message.done`: os metadados finais (modelo, tokens, `finish_reason`, motores);
  - `error`: o tipo de erro e a mensagem.
- **Persistência:**
  - a resposta é guardada quando chega `message.done`;
  - se o cliente cancelar ou desligar, o texto parcial fica guardado com o estado `cancelled` e a marca "resposta interrompida", porque o utilizador já o viu;
  - os tokens são contabilizados pela utilização real, se existir, ou pelos tokens gerados até ao corte.
- **Modo Engenharia:** continua sem streaming nesta fase. O motor determinístico devolve o resultado inteiro, e é rotulado assim.
- A quota de pedidos, a concorrência por chave, o isolamento por `owner` e os scopes ficam como estão.

### 4. Clientes

- Novo cliente (`apps/aurora-universal/web`):
  - usa `fetch` com `ReadableStream` quando o transporte é o browser;
  - usa `auroraNative.requestStream`, quando a ponte o expõe;
  - sem nenhum dos dois, volta ao modo atual (assíncrono, resposta completa).
- **Contrato novo e opcional da ponte:** `requestStream(method, url, headers, body, onChunk, signal)`. A ponte Electron do `apps/aurora-chat` (ConstruPilot) não é alterada nesta fase.

### 5. Runtime de desenvolvimento

`ops/dev/ollama_llamacpp_adapter.py` passa a suportar `stream: true`, com blocos no mesmo formato do Ollama. Já gera internamente em stream e já interrompe a geração quando o cliente desliga.

## Testes que provam

- **Unitários, com o Core simulado:**
  - a ordem dos eventos;
  - a persistência no `done`;
  - a persistência parcial no cancelamento;
  - os tokens;
  - o isolamento entre chaves;
  - a quota;
  - um erro a meio do stream;
  - `stream: false` sem alterações.
- **Guardian:**
  - um bloco inválido;
  - um bloco demasiado grande;
  - o prazo entre tokens;
  - o cliente a desligar, que tem de fechar o motor;
  - as métricas.
- **E2E real (pesos reais em CPU)**, com medições de:
  - o tempo até ao primeiro token, comparado com o tempo da resposta completa;
  - o cancelamento a meio, que tem de ser confirmado pelo contador do adaptador;
  - o turno seguinte depois do cancelamento.
- **Interface:** o texto aparece progressivamente (há várias leituras do DOM com comprimentos crescentes), nos temas claro e escuro.
- **Regressão:** `parity`, `phase2`, `admin_keys`, `dashboard_ui` e `auth_ui` têm de dar resultados iguais aos da base.

## Riscos

- **Risco no Core e no Guardian:** é uma alteração em código que está em produção no Acer. Fica num ramo, e a via sem streaming não muda.
- **Uso de memória:** os streams longos ocupam lugares na fila durante mais tempo. Mitigação: prazos e a mesma concorrência por chave.
- **Versão do Ollama no Acer:** é desconhecida, por isso é preciso confirmar o suporte de `stream_options` e de `usage`. Não foi medido no Acer.

## Revisão (ferramenta Advisor, 2026-12-09) — alterações ao desenho

1. **Guard do Gateway:**
   - as rotas com streaming não podem passar pelo `CAPTURE` (que acumula a resposta);
   - os tokens são contados no fim do stream;
   - o lugar de concorrência por chave fica ocupado até o stream fechar;
   - prova: o primeiro delta chega ao socket antes do fim da geração, e uma chave com `max_conc=1` recebe 429 num segundo pedido feito durante um stream aberto.
2. **Rota nova no Core para o streaming**, por exemplo `/v1/core/chat/stream`. A rota atual `/v1/chat/completions` continua byte a byte igual (`stream: true` continua a dar 400). O SSE acumulado do Gateway (`/v1/chat/completions`) não muda nesta fase.
3. **Capacidade libertada sempre:** o semáforo de capacidade é libertado num `finally`, também quando o pedido é cancelado. Teste: cancelar vários streams e confirmar que um pedido normal a seguir funciona.
4. **Erros antes do primeiro token:**
   - continuam a ser erros HTTP normais (503, 429, modelo desconhecido), sem abrir o stream com 200;
   - os prazos são dois e separados: o do primeiro token (o arranque a frio já demorou 47,7 s) e o entre tokens.
5. **Validação dos blocos:** aceita o último bloco, que vem com `choices` vazio e `usage`, e o `[DONE]`.
6. **Cancelamento:**
   - o cancelamento sem streaming fica como está (não guarda nada);
   - para os streams, falta definir como a mensagem `cancelled` entra no contexto, no pai por omissão do envio, na regeneração e na exportação, com um teste para cada caso;
   - o modo Engenharia com `stream: true` responde com um único `message.delta` seguido de `done`, rotulado como cálculo determinístico.
7. **Regressão:** acrescentar `guardian_test_container.py`, na base e no ramo. O stub de streaming é novo; o stub antigo não muda.
8. **Classificação: PARTIAL.**
   - O backend é real, mas o cliente só chega ao streaming pela ponte de teste, porque não há CORS nem `requestStream` nas shells.
   - Para chegar às pontes atuais, o `GET /v1/tasks/{id}` passa a expor o texto acumulado, e o cliente pode consultá-lo.
9. **Commits:** o Core e o Guardian ficam num commit separado, com os seus testes e hashes, para o proprietário os poder rever ou descartar sozinhos.
