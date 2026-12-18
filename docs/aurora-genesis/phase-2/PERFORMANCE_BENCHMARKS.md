# Testes de capacidade: fase G

## Estado: **NÃO MEDIDO**
Não houve testes de carga para 1, 10, 50, 100 ou 500 utilizadores. Faltam um ambiente autorizado com GPU e modelos e uma autorização de custo (decisão 8). Não se apresentam números nem extrapolações.

## O que se sabe (com a sua classe)
| Facto | Fonte | Classe |
|---|---|---|
| Uma H100 em produção; contexto 64k; respostas até 4096 tokens | fotografia `producao-gpu/` | declarado |
| O Core limita a concorrência com um semáforo (`server/main.py`); o Gateway limita por chave (`max_conc`) e por quota | código | IMPLEMENTED |
| Os extras pesados (vídeo, 3D, visão) partilham uma via `lane.heavy` | código | IMPLEMENTED |
| Tempos por pedido em CPU com modelos pequenos (fase I, outro ramo) | `docs/universal/evidence/` | VERIFIED_REAL, **não representativo** da GPU |

## Plano de medição (a executar quando autorizado)
1. **Ambiente:** máquina de ensaio igual à de produção (H100). Nunca a de produção com utilizadores.
2. **Cenários por nível** (1/10/50/100/500 utilizadores virtuais):
   - chat curto, 80% do tráfego;
   - chat longo, 10%;
   - visão, 5%;
   - documento, 5%;
   - vídeo e 3D medidos à parte, um de cada vez, porque ocupam a GPU durante minutos.
3. **Medidas:**
   - p50, p95 e p99 do primeiro token e do pedido completo;
   - tokens/s por utilizador;
   - taxa de erro e de 429/503;
   - VRAM e utilização da GPU;
   - fila do semáforo do Core.
4. **Critério de capacidade:** maior nível com p95 do primeiro token abaixo do objetivo do proprietário e erros abaixo de 1%. O objetivo ainda não foi definido.
5. **Ferramenta:** um script com `httpx` assíncrono e chaves de teste próprias, a escrever. Resultados em `evidence/carga_<data>/` com o commit e a configuração.

## Pressupostos que qualquer extrapolação teria de declarar
- Uma GPU serve um modelo de cada vez na memória. Trocar de modelo custa segundos.
- O Ollama processa pedidos em paralelo até `OLLAMA_NUM_PARALLEL`. Valor na produção: desconhecido.
- 500 utilizadores registados não são 500 em simultâneo. A relação tem de vir de dados de uso reais, que não existem.
