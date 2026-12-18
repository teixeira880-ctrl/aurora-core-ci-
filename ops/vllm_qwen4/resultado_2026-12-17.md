# qwen4 no vLLM — ensaio de 17/12/2026 (GPU de produção, porta 8802, 15 min)

Modelo: chwar102145/Qwen4-35B-A3B-W4A16-G128-AutoRound (INT4 só nos especialistas; tabela n-gram de 38 GiB na RAM).
Motor: imagem Docker vllm/vllm-openai:qwen4 (o vLLM 0.35.0 instalado não reconhece Qwen4MoeForConditionalGeneration).
Memória: pesos 21,9 GiB; KV fp8 4 GiB (197 737 tokens, 6 pedidos de 32k em simultâneo); arranque ~3 min.

| Teste | Resultado |
|---|---|
| Texto PT (2 frases) | 1,0 s, correto |
| Chamada de ferramenta | correta (largura 3,5, comprimento 4,2) |
| JSON | válido |
| Imagem (planta sintética, 2 áreas) | 23,45 e 12,08 certas; resposta com termos do Brasil (sem a mensagem de sistema PT-PT da produção) |
| 1 pedido | vLLM 1,3 s · Ollama 2,1 s |
| 6 em paralelo | vLLM 1,9 s · Ollama 10,3 s |
| 12 em paralelo | vLLM 3,0 s · Ollama 16,9 s |

Incidente na 1.ª corrida: o contentor demorou a sair e a cópia de reserva da aurora-4b no Ollama recarregou quase toda em CPU.
Reposta (10,9 GB na GPU) e regressão 24/24. Na 2.ª corrida (`--init`, espera pela saída do contentor) a memória voltou a 61 007 MiB.

Ainda não feito: bancos completos (plantas, 120 ferramentas, raciocínio) contra o vLLM; mudança do router; serviço systemd.

## Bancos completos (mesmos pedidos, os dois motores) — 17/12 19:20–19:35
| Banco | qwen4 no vLLM | qwen4 no Ollama |
|---|---|---|
| 120 ferramentas, 24 pedidos | 14/24 (13 com argumentos completos), mediana 0,9 s | não medido: o Ollama caiu no 1.º pedido (ver abaixo); hoje de manhã 12–14/24, mediana 5–7 s |
| Raciocínio (20) | 18/20 (as mesmas 2 falhas de formato de sempre: "9 000", "yes." com explicação) | hoje de manhã 18/20 |
| Plantas Conflans p17–19: PDF | 3/3 certas | 3/3 certas |
| Plantas Conflans só imagem (172 valores) | 148 certos, 0 errados, 24 a confirmar, repetível 6/6, 158 s | 148 certos, 0 errados, 24 a confirmar, repetível 6/6, 209 s |

Correção encontrada: o leitor manda 10 imagens por pedido; o vLLM aceitava 8 → `--limit-mm-per-prompt image 16`.
Incidente: com o vLLM de ensaio e o Ollama ao mesmo tempo na GPU, o pedido de 70k tokens ao Ollama fez cair o llama-server;
o Ollama esteve indisponível ~4 min (18:22–18:26 UTC) e voltou sozinho.

## Mudança em produção (19:36–20:00)
- `aurora-qwen4-vllm` (Docker, porta 8802) + `aurora-ponte` (11437: traduz /api/chat, /api/generate e /v1 do Ollama; reserva no Ollama).
- Router (11436) → ponte em vez do Ollama (`ROUTER_OLLAMA_PORTA=11437`); leitor de plantas pelo router; ciclo noturno pára o vLLM durante o treino e volta a ligá-lo.
- O core só deixava 1 pedido de cada vez: `asyncio.Semaphore(1)` e o Guardian com `AURORA_GUARDIAN_MAX_ACTIVE=1` (+ fila de 3 por cliente).
  Agora `CORE_CAPACIDADE=8`, `AURORA_GUARDIAN_MAX_ACTIVE=8`, `MAX_QUEUE=16`, `MAX_QUEUE_PER=8`.
- reg_check4.sh deixou de pedir o qwen4 diretamente ao Ollama (carregava-o outra vez e enchia a GPU).

| Medida | Antes | Depois |
|---|---|---|
| Regressão | 24/24 | 24/24 (três vezes) |
| 6 pedidos em simultâneo ao core | 5,4 s, 2 recusados (503) | 1,7 s, 0 recusados |
| 12 / 16 em simultâneo | — | 3,6 s / 4,4 s, 0 recusados |
| 120 ferramentas pelo gateway | 12–14/24, mediana 5–7 s | 15/24, mediana 1,5 s |
| Conflans p18 imagem pela rota | 16/19, 0 errados | 16/19, 0 errados, 15 s |
| Memória da GPU | 61 GB | 58 GB |

Cópias para voltar atrás: /root/antes_vllm_20261217_183650, /root/aurora.env.antes_*, /root/reg_check4.sh.antes_vllm_*.
