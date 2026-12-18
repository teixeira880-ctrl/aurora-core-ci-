# Aurora Unified API v0.3.0 — fase 2b

Pilha: **núcleo** `server.main:app` (8000, Guardian) · **worker RC5.9** (8002, `.venv-vision`, token por arranque) · **gateway** (8001, única entrada remota).
O gateway só fala com o núcleo (lista fixa de rotas) e com o worker; nunca com o Ollama. Cloudflare Tunnel **não** é iniciado por nenhum script.

## Comandos
**Ciclo de vida = lançador oficial `C:\AuroraAPI\AURORA.ps1`** (start | stop | restart | status | test | update | rollback). Este diretório não tem lançador próprio: `aurora_unified\AURORA.ps1` e os `START/STOP/STATUS/TEST/ROLLBACK_AURORA_UNIFIED.ps1` apenas reencaminham para o oficial. O oficial delega em `control.py` (start/stop/test), que inicia/regista o worker e o gateway (PIDs em `data\state.json`).
Ferramentas da Unified (sem ciclo de vida), em `C:\AuroraAPI\aurora_unified`:
```
.\AURORA.ps1 install        # diagnóstico só-leitura (dependências, como o :8000 foi lançado, .NET, Tesseract)
.\AURORA.ps1 keys create chat,calc,embeddings,orchestrate,documents rate=30 max_conc=2 max_steps=24 rate_steps=120 label=construpilot delegate_tenants=1
.\AURORA.ps1 keys update <id> delegate_tenants=1 | list | revoke <id> | rotate [min]
.\AURORA.ps1 bench [--suite f.jsonl --arm B=url|key --repeat N]   # recolha A/B/C para a sessão de controlo de qualidade
.\AURORA.ps1 restore-core   # repõe main.py/v888_guardian.py/core_lab.py originais (backups\core-fix-20261202); NÃO reinicia nada
```
`control.py rollback` (revoga TODAS as chaves) exige `--confirm-revoke-all-keys`; o rollback oficial é o do lançador da raiz. `start --restart-core` está obsoleto: use `AURORA.ps1 restart -Yes -AdoptCore` na raiz.
Antes: parar o gateway antigo (porta 8001) com o lançador oficial.

## Isolamento entre clientes e cancelamento
- **Identidade = id da chave emitido pelo servidor** (aleatório, imutável). O dono dos ficheiros/memória/tarefas é `sha256(id da chave [+ tenant])`; o label é só informativo. `X-Aurora-Tenant` (sub-partição por utilizador final) só é aceite em chaves com `delegate_tenants=1` e com formato validado; caso contrário 400 (falha fechada). Duas chaves nunca partilham recursos, mesmo com o mesmo label.
- **Cancelamento efetivo:** cliente que sai → o gateway cancela o trabalho → o núcleo cancela o pedido ao Ollama (liberta a vaga do Guardian); trabalhos PDF/OCR/visão/tabela/planos correm num **processo filho** do worker que é morto com toda a árvore (Tesseract, .exe, chamadas ao modelo) ao cancelar ou ao fim do prazo (`AUA_WORKER_JOB_TIMEOUT`, 120 s). Validado no Linux com carga sintética; **por validar no Windows e com Ollama real** (ver `docs\PENDENTES.md`).

## Correções no núcleo (origem, sem contornar o Guardian) — backups em `backups\core-fix-20261202`
1. `/v1/core/ask` já não chama o `:8000` por HTTP (re-entrava no Guardian e dava sempre 503). Passa a usar `run_inference()` em processo, dentro da vaga que já detém.
2. O Guardian cancela o pedido quando o cliente desliga (ou ao fim de 200 s): a ligação ao Ollama fecha e a vaga liberta-se. O corpo é lido **antes** de ocupar vaga (slow-loris já não bloqueia inferência).
3. Fila central partilhada no Guardian: fair queueing por *principal* (`X-Aurora-Principal`; sem cabeçalho = `personal`, peso 2) + *aging* de 20 s contra starvation; limites `AURORA_GUARDIAN_MAX_QUEUE` (6), `..._MAX_QUEUE_PER` (3), `..._QUEUE_WAIT` (30 s), `..._MAX_ACTIVE` (1). Cheio/expirado → 503 `GUARDIAN_BUSY` + Retry-After. `POST /v1/scheduler/lease` deixa motores que chamam o modelo fora do núcleo (visão) partilharem a mesma vaga.
4. Novo `POST /v1/embeddings` no núcleo (bge-m3, 1024 dim., via Guardian).
O principal não é uma fronteira de segurança (o núcleo continua protegido pela chave); só serve a equidade.

## Motores (workers) e orquestração
`worker.py` importa os motores existentes de `experimental\rc575` (sem copiar): `rc_pdf`/`rc_pdf_search` (PDFium + OCR), `rc_ocr` (Tesseract, só `eng`), `rc_vision` (qwen3-vl), `rc_table`, `rc577_science`, `rc59_research`; memória isolada por dono (id da chave [+ tenant delegado]) sobre o mesmo `Corpus`; `engines\ifc` e `engines\dwg` (.exe) como **inventário**.
`POST /v1/aurora/run` escolhe motores por pedido: anexos (PDF/imagem/CSV/IFC/DWG) e intenção do texto; encadeia vários (ex.: PDF → OCR se preciso → extração → cálculo determinístico). O LLM só interpreta/redige; **todo o número interpretado tem de constar do texto/documento**, senão a Aurora abstém-se. Respostas incluem `plan`, `engines_used`, `steps`, `limitations`.
Endpoints: `/v1/files` (multipart ou JSON), `/v1/documents/analyze`, `/v1/images/analyze`, `/v1/aurora/run`, `/v1/aurora/memory`, `/v1/tasks` (tipos calculation|chat|orchestrate|document|image; progresso e DELETE), `/v1/embeddings` (`aurora-embed-m3`, float ou base64), mais os da fase 1.
Plantas/DWG/IFC: **não** é declarada interpretação de plantas. Os motores declaram `measurement_authorized=false` e `production_ready=false`; o registo limita-os a EXPERIMENTAL.

## Limites por chave e turnos de ferramentas
`rate` (pedidos independentes/min), `max_conc` (simultâneos), `rate_steps` + `max_steps` (passos internos de um *turno*). O 1.º pedido sem cabeçalho devolve `X-Aurora-Turn`; o cliente repete esse cabeçalho nos passos seguintes do mesmo turno (tool calls até 24): contam no limite de passos, não no `rate`. Ids de turno inventados não valem. Scopes por defeito: chat, calc, embeddings, orchestrate; `files/documents/vision/plans/memory` têm de ser concedidos (PDFium não tem isolamento de privilégios).
Ficheiros: pasta privada por dono (id da chave [+ tenant delegado]), TTL 1 h, 20 ficheiros/64 MB, tipos validados por extensão+assinatura, apagamento com sobrescrita.

## Integração ConstruPilot
- `OPENAI_BASE_URL=<url>/v1`, `OPENAI_API_KEY=cpk_…`; `ANTHROPIC_BASE_URL=<url>`, `ANTHROPIC_API_KEY=cpk_…` (Bearer e `x-api-key` aceites). Header opcional `X-Aurora-Tenant`.
- Modelos: `aurora-fast`, `aurora-pro`. Alias `gpt-*`/`claude-*` só via `AUA_ALIASES='{"gpt-4o-mini":"aurora-fast"}'` (desligado por defeito).
- Descobrir capacidades: `GET /v1/capabilities` (AVAILABLE só com validação real registada; senão EXPERIMENTAL/UNAVAILABLE).
- Endpoints: `/v1/chat/completions`, `/v1/responses`, `/v1/messages`, `/v1/models`, `/v1/capabilities`, `/v1/calculations` (concrete_volume), `/v1/tasks` (POST/GET/DELETE; type calculation|chat), `/health`, `/ready` (todos com autenticação).
- Não suportado (400 `unsupported_feature`, nunca degradado em silêncio): `stream:true`, imagens/ficheiros no chat, `strict:true` em JSON schema, tools não-função (web_search), estado no servidor (`previous_response_id`), `thinking`.
- Function calling: tools passam ao modelo, o cliente executa. Correção depende do modelo (EXPERIMENTAL até validar com os 147 tools da ConstruPilot).
- Erros: 401 só para chave inválida; sobrecarga = **503 `server_overloaded` + Retry-After**; 429 `rate_limit_exceeded` (sem "quota"); nunca 402. `/v1/messages` devolve erros no formato Anthropic.
- Limite por chave: 10 pedidos/min por defeito; passos de um turno (`X-Aurora-Turn`) contam em `rate_steps`/`max_steps` (ver acima). Reenviar o cabeçalho eleva o teto efetivo a `rate_steps`.
- Timeouts: o núcleo espera até 30 s em fila e processa até 200 s por pedido; configure o cliente ≥ 240 s. Cancelamento: `DELETE /v1/tasks/{id}` ou fechar a ligação (o gateway deixa de esperar, mas a faixa só liberta quando o Guardian ficar livre).
- Traço de paridade: cabeçalhos `X-Request-Id`, `X-Aurora-Core-Request-Id`, `X-Aurora-Components`.
```python
from openai import OpenAI
c = OpenAI(base_url="https://<tunnel>/v1", api_key="cpk_…", timeout=180)
print(c.chat.completions.create(model="aurora-pro", messages=[{"role":"user","content":"Olá"}]).choices[0].message.content)
```
```ts
import OpenAI from "openai";
const c = new OpenAI({ baseURL: "https://<tunnel>/v1", apiKey: process.env.AURORA_KEY, timeout: 180_000 });
const r = await c.responses.create({ model: "aurora-fast", input: "Calcula…" });
```
Cálculo: `POST /v1/calculations {"operation":"concrete_volume","inputs":{"area_m2":240,"thickness_cm":18,"extra_percent":7}}` → 46.224 m³ (motor determinístico do núcleo). Os motores determinísticos da ConstruPilot mantêm-se; a Aurora só complementa.
- Ficheiros / tarefas (exemplos):
```
curl -H "Authorization: Bearer cpk_…" -F purpose=user_data -F file=@laje.pdf http://127.0.0.1:8001/v1/files          # -> {"id":"file-…"}
curl -H "Authorization: Bearer cpk_…" -H "Content-Type: application/json" -d '{"files":[{"file_id":"file-…"}],"input":"Qual a espessura da laje?"}' http://127.0.0.1:8001/v1/documents/analyze
curl -H "Authorization: Bearer cpk_…" -d '{"type":"orchestrate","input":{"input":"volume de betão laje 240 m2 18 cm 7%"}}' http://127.0.0.1:8001/v1/tasks   # 202 {"id":"task_…"}
curl -H "Authorization: Bearer cpk_…" http://127.0.0.1:8001/v1/tasks/task_…            # estado/progresso/resultado
curl -X DELETE -H "Authorization: Bearer cpk_…" http://127.0.0.1:8001/v1/tasks/task_…  # cancelar (chat: liberta a vaga do Guardian; worker: só deixa de esperar)
```
- `status` de resultados orquestrados: completed | abstained | unverified | experimental | incomplete. "Fundamentado" significa que o número aparece na fonte, não que foi atribuído ao parâmetro certo: o cliente deve verificar `parsed`.
- Isolamento (ficheiros, memória, tarefas) = id da chave emitido pelo servidor (+ tenant só em chaves com `delegate_tenants`); ver secção acima.

## Estado de validação (honesto)
| Item | Ambiente de teste | Resultado |
|---|---|---|
| Guardian: cancelamento, fila justa, aging, lease, core/ask | núcleo **real** + Ollama **simulado** (Linux) | 14/14 |
| Worker: PDF nativo/digitalizado, OCR, tabela, ciência, pesquisa, memória | motores **reais** (PDFium, Tesseract), entradas sintéticas (Linux) | 15/15 |
| Gateway fase 2 (files, embeddings, orquestração, tasks, limites, segurança) | motores reais + LLM/visão **simulados** | 44/44 |
| Regressão fase 1 | núcleo real + Ollama simulado | 31/31 |
| **Windows (Ollama real, qwen3-vl, bge-m3, IFC/DWG .exe)** | — | **NÃO EXECUTADO** — `AURORA.ps1 test` |
Estados de capacidade: nada é AVAILABLE até o ledger ter validação real do Windows (e só para a versão atual do build).

## Por validar / limitações
- Contexto efetivo dos modelos desconhecido (limite conservador de 24 000 caracteres).
- Cancelar uma tarefa de worker (PDF/OCR/tabela) só deixa de esperar; o worker conclui o trabalho em curso (≤ 12–90 s).
- `rc_vision` e o chat do núcleo partilham a vaga via lease; com um núcleo antigo (sem lease) a visão não é serializada com o chat.
- Pesquisa é lexical (todos os termos na mesma passagem); `search.web` indisponível por política (SSRF).
- Agentes, sandbox, Studio, áudio, geração de imagens, streaming: UNAVAILABLE.
- Não feito: matemática determinística geral (cai para chat LLM); motores v82–v88 do núcleo (pesquisa/evidência/memória) e `rc575_symbolic` não foram auditados nem integrados; DWG/IFC apenas inventário (EXPERIMENTAL, sem medição).
- `search.web` está desligado por decisão de política minha (SSRF); confirme se pretende outra.
- O Guardian agora enfileira todas as rotas `/v1/*` de inferência (até 30 s) e corta aos 200 s; GET de leitura (`/v1/models|system|stats|engines|guardian/status`) estão isentos da fila.
- Nada foi executado no Windows nem nenhum script PowerShell; as correções do núcleo só entram em vigor no próximo reinício do núcleo.
- Documentação adicional: `docs\VALIDACAO_FASE2.md` (testes e simulados), `docs\PENDENTES.md` (v82–v88 e restantes), `docs\PARIDADE_CAPACIDADES.md`.
