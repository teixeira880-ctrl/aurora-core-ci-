# Mapa da arquitetura atual (base `ac6ce63`)

```
Internet ──► cloudflared (túnel; N/V aqui)
                │  tudo chega como 127.0.0.1
                ▼
┌───────────────────────────── Gateway Unified (FastAPI, loopback) ─────────────────────────────┐
│ Guard: Bearer → keystore.json (sha256, tombstones) · contador de falhas GLOBAL (F01)           │
│ âmbitos · quotas dia/mês (ledger JSONL) · rate/conc em memória (F12) · tenant = sufixo (F21)   │
│ Lanes: heavy (2 ativos + 6 em espera) · worker (1 + 4)                                         │
│  /v1/chat|responses|messages ─┐   /v1/calculations ──(lane heavy, F04)──┐                      │
│  /v1/aurora/run ─► Orquestrador: regex → plano → LLM parse JSON → grounded() → motor/chat      │
│  /v1/files (TTL 1 h, 64 MB, magic bytes) · /v1/aurora/memory (lexical) · /v1/tasks (memória)   │
└───────────────┬───────────────────────────────────────────────┬────────────────────────────────┘
                │ allowlist de 7 rotas (core_client.py:8)        │ X-Worker-Token (hmac)
                ▼                                               ▼
┌──────── Core (FastAPI, loopback) ────────┐        ┌──────── Worker (http.server) ────────┐
│ Guardian: MAX_ACTIVE=1, fila 6, aging,   │        │ LOCK: 1 trabalho de cada vez          │
│ buffer da resposta ≤16 MiB, valida JSON  │        │ subprocesso isolado: pdf/ocr/visão/   │
│ Semaphore(1) → Ollama 127.0.0.1:11434    │        │   tabela/plantas (timeout 120 s)      │
│   (porta fixa, F06)                      │        │ no processo: science.eval (F18),      │
│ compute.concrete_volume (Decimal)        │        │   memória lexical por owner           │
│ 13 routers de laboratório v8…v90 (F16)   │        │ plantas → engines/{ifc,dwg} (.NET)    │
│ admin_api (cookie, CSRF, setup único)    │        │   só inventário                       │
└──────────────┬───────────────────────────┘        └───────────────────────────────────────┘
               ▼
        Ollama: granite3.3:2b (fast) · qwen3:4b (pro) · bge-m3 · qwen3-vl:4b (visão)

Supervisor (Windows): arranca e vigia os serviços, segredos no Credential Manager, túnel e Ollama
Dashboard: HTML estático de 835 KB servido em loopback
Laboratório experimental/rc575: 9 módulos carregados pelo worker; o restante está fora da produção
Legado gateway/: proxy Ollama com keystore próprio (duplicado)
```

## Propriedades estruturais

| Propriedade | Estado atual | Ref. |
|---|---|---|
| Nós | Um (estado em ficheiro JSON, JSONL, disco e memória) | F12 |
| Débito de inferência | 1 pedido de cada vez (Guardian + Semaphore) | F05 |
| Isolamento do cálculo | Não: partilha a lane `heavy` e o slot do Guardian | F04 |
| Identidade | Chave → owner = sha256(id + tenant)[:12] | F21 |
| Multiempresa e produto | Inexistente | F21 |
| Fornecedor de modelos | Só Ollama local, com porta fixa no Core | F06 |
| Contratos | `/v1` compatível com OpenAI e Anthropic; sem esquema versionado próprio para cálculo | F21 |
| Sistema operativo alvo | Windows (Acer); Linux funcional para Core, Gateway e worker | S01, F11 |
