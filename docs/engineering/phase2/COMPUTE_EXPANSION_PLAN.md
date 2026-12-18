# Plano de expansão de computação (multi-GPU) — Etapa B

**Estado:** contrato e validação implementados (`server/compute_resources.py`, 6 testes em `test_p2_stage_b_resources.py`), reportados só em leitura no `/v1/guardian/status` (`compute_resources`). O caminho dos pedidos **continua** a usar o Ollama local. **Não foi iniciada nem contratada infraestrutura paga.**

## 1. O que o contrato cobre (pedido §9)

| Cenário | Como se declara | Verificado em teste |
|---|---|---|
| Uma GPU (hoje) | Por omissão: `local-ollama`, loopback, `max_concurrency` = `AURORA_GUARDIAN_MAX_ACTIVE` (1) | `test_default_is_todays_single_local_server` |
| Várias GPUs num servidor | Um backend com `devices: [{id, vram_mb}, …]` e `max_concurrency` próprio | `test_one_server_several_gpus…` |
| Servidores distribuídos (LAN) | Um backend por servidor, `location: "lan"` | idem |
| GPUs externas alugadas | `location: "rented"`, só HTTPS, sem credenciais no URL (as chaves vão para o cofre do ambiente) | `test_rejections` |
| Modelos diferentes em GPUs diferentes | `models` e `tasks` por backend; o encaminhamento exige **modelo e tarefa** | `test_one_server…` (visão num backend, chat noutro) |

Estado por recurso: `available`, `degraded`, `draining`, `down`. O encaminhamento escolhe:
1. só backends `available` que servem o modelo **e** a tarefa e ainda têm capacidade;
2. entre esses, o menos carregado (`active / max_concurrency`);
3. `degraded` só como último recurso;
4. se nenhum servir, `None`, e o chamador responde 503. **Nunca troca de modelo em silêncio.**

## 2. Regras que não se negociam

- **A VRAM não se soma.** Cada dispositivo declara a sua. Um modelo com `vram_mb_required` maior do que o maior dispositivo é rejeitado («VRAM is not summed across devices»). O paralelismo tensorial é recusado até haver necessidade demonstrada e um servidor que o suporte.
- **Uma configuração inválida nunca é usada.** Fica o comportamento atual e o erro aparece no estado (`config_error`).
- **Sem credenciais na configuração.** URLs com utilizador, palavra-passe ou query são rejeitados. O estado não publica URLs.

## 3. Passos seguintes, só com necessidade demonstrada (Etapa C ou posterior)

1. **Ligar o encaminhamento ao caminho de inferência.** Um `Scheduler` de inferência **por backend** (a classe `inference` passa a `inference:<backend>`) e `run_inference` a usar o URL do backend escolhido. Isto também resolve o F06 (porta do Ollama fixa).
2. **Saúde por backend.** Sonda periódica que muda `state`, e só então um disjuntor por backend (ver CONCURRENCY_ARCHITECTURE §3).
3. **Servidor com batching** (vLLM ou equivalente) num backend. A concorrência real por GPU é medida com o modelo real **antes** de subir `max_concurrency`. Os números deste documento são de um modelo simulado e não dizem nada sobre GPUs.
4. **Antes de qualquer compra.** Medir com o hardware atual a VRAM por modelo, os tokens/s e a latência p95 com 1, 2 e 4 pedidos simultâneos no Ollama real, numa janela de ensaio autorizada e fora da instalação comercial.

## 4. O que a Etapa B **não** prova

- Não houve inferência real. Todos os tempos de modelo vêm de um stub com atraso fixo (`STUB_DELAY`, `STUB_VISION_DELAY`).
- O débito de chat medido (0,5/s com 2 s por pedido) é o de **um** pedido de cada vez, por desenho. Não é uma medida de capacidade de GPU.
- O contrato multi-GPU foi validado com dados, não com GPUs.
