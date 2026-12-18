# Aurora Compute — arquitetura

Estado: **desenho** sobre um contrato que existe só no ramo `engineering/project-absolute-phase2` (commit `185b779`), **pendente do Gate B**. Nada foi contratado nem medido.

## 1. Estado atual

**Instalação real** (Acer):

- um servidor Ollama em `127.0.0.1:11434` (`server/main.py:43`);
- uma inferência de cada vez: `asyncio.Semaphore(1)` em `server/main.py:50` e o Guardian (`server/main.py:495-497`).

**Contrato do commit `185b779`** (`server/compute_resources.py`):

- tipos de backend `ollama` e `openai-compatible`;
- localizações `local`, `lan` e `rented`;
- **`TASKS = {chat, embeddings, vision}`**;
- VRAM declarada **por dispositivo e nunca somada**;
- **`tensor_parallel` rejeitado**: um modelo tem de caber num único dispositivo;
- URLs sem credenciais;
- `local` só em loopback e `rented` só em HTTPS;
- configuração inválida é ignorada e reportada em `config_error`.

## 2. Proposta

Faseada; cada fase depende da anterior e de aprovação.

| Fase | Configuração | Alteração ao contrato |
|---|---|---|
| C0 | Acer como hoje | nenhuma |
| C1 | segunda GPU ou servidor na LAN | nenhuma: um backend `lan` com os seus dispositivos |
| C2 | GPU dedicada alugada | nenhuma: backend `rented` HTTPS, credencial no cofre do ambiente; **exige autorização de custo** |
| C3 | multi-GPU num modelo | acrescentar `tensor_parallel` com validação de topologia; hoje rejeitado |
| C4 | multi-servidor | fila e afinidade por modelo; o `route()` atual já escolhe por capacidade |

Novas tarefas (`ocr`, `rerank`, `documents`, `geometry`) exigem alargar `TASKS` e os testes `test_p2_stage_b_resources.py`.

## 3. Comparação de configurações de VRAM

**Não há números nesta fase.** O pedido pede requisitos baseados em benchmarks, e nenhum foi executado. O método está em `BENCHMARK_PLAN.md`.

A comparação exige, por modelo e quantização:

- VRAM medida no pico;
- tokens/s;
- latência p50/p95;
- contexto testado.

Até lá, o único dado disponível é o **tamanho dos pesos** (contagem de parâmetros do Hub em `catalog/technologies.json`, campo `hardware`). Esse valor **não é VRAM**.

Como o contrato não junta VRAM, cada comparação multi-GPU tem de assumir que o modelo cabe num único dispositivo.

## 4. Invariantes (já testadas no ramo phase2; manter)

- A VRAM nunca é somada entre dispositivos.
- Nenhuma credencial na configuração.
- Não há fallback silencioso de modelo.
- Uma configuração inválida não é usada.

## 5. Decisões do proprietário

- Gate B (pendente).
- Qualquer fase C2 ou superior implica custos e exige autorização expressa.
