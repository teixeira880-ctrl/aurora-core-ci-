# Aurora-27B — afinação do Qwen3.8-27B com dados nossos

Fase 2 do cérebro da Aurora. Fase 1 (`ops/gpu/instalar_gpu.sh`): Qwen3.8-27B tal como sai da Alibaba.

| Passo | Ficheiro | Onde |
|---|---|---|
| 1. Dados (origem, licença, exames fora, sem duplicados) | `construir_dados.py`, `fontes.json` | GPU |
| 2. Ensaio de 5 passos e treino LoRA / QLoRA | `treinar.py` | GPU |
| 3. Juntar, converter para GGUF, criar `aurora-27b` no Ollama | `exportar.sh` | GPU |
| Tudo seguido | `treinar_gpu.sh`, lançado por `ops/gpu/TREINAR_GPU.cmd` | PC → GPU |
| Comparar com o Qwen base | `ops/gpu/TESTAR_CEREBRO.cmd aurora-27b` | PC |

## Regras dos dados
- Excluídos automaticamente: textos escritos por modelos comerciais (Claude, ChatGPT, Gemini…), unidades por validar,
  perguntas de exame (`teste.jsonl`, `validacao.jsonl`, `--exames`), duplicados. Sem perguntas de exame, o construtor recusa correr.
- Hoje as 82 unidades de `knowledge_v9.jsonl` foram propostas pelo Claude: ficam fora do treino (continuam na pesquisa da Aurora).
- Fontes aceites: conversas escritas pela equipa (`dados_proprios/`), unidades redigidas por pessoas, OASST2 e Aya Dataset (escritos por pessoas, Apache-2.0, todas as línguas; por omissão 10 000 conversas OASST2 e até 4 000 Aya por língua principal).
- O construtor recusa treinar com menos de 200 exemplos.

## Verificado / por verificar
- Verificado em CPU com um modelo minúsculo aleatório: construção dos dados, exclusões, treino de 3 passos, gravação do adaptador.
- Por verificar na GPU: carregamento do Qwen3.8-27B, nomes das camadas treinadas (o ensaio de 5 passos mostra-os),
  memória, conversão GGUF da arquitetura qwen35 no llama.cpp. O modelo exportado é só texto (a visão fica no `qwen3.8:27b`).
- Juntar o adaptador em `exportar.sh` usa ~60 GB de RAM; o disco precisa de ~200 GB livres.
