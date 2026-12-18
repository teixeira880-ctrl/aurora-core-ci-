# Arquitetura (alvo e estado)

```
Clientes (web, Electron, Android) ──HTTPS──▶ Unified Gateway (chaves, limites, contabilização, isolamento por proprietário)
        │                                          │
        │                                          ├─ conversations.py  (histórico em árvore, modos)        [este ramo]
        │                                          ├─ orchestrator.py   (motores determinísticos, ficheiros) [existente]
        │                                          ├─ tasks.py          (segundo plano, cancelamento)        [existente]
        │                                          ▼
        │                                   Core + Guardian (fila justa, verificação) ──▶ runtime de modelos (Ollama no Acer)
        └─ (futuro) motores multimodais atrás do mesmo Gateway, cada um com um contrato e um worker isolado
```

## Princípios
- **Uma entrada.** O Gateway é a única superfície remota. Os motores ficam em loopback ou atrás de workers com token.
- **Dono explícito.** Todo o estado do utilizador é guardado com o `owner` derivado do id da chave (e do tenant delegado). Toda a consulta filtra pelo `owner`. Um recurso de outro dono recebe a mesma resposta que um inexistente.
- **Inferência só pelo Core.** Os módulos novos não abrem caminhos próprios para modelos. O Guardian vê tudo.
- **Determinístico antes de generativo.** Os cálculos de engenharia vão aos motores. O modelo não produz números de engenharia.
- **Honestidade de estado.** As capacidades sem implementação real respondem `unsupported_feature`, nunca com uma simulação.

## Contrato proposto para motores multimodais (por implementar)
Um pedido cria uma tarefa (`POST /v1/tasks`, com `type` ∈ {image, speech, transcription, video, music}) com entradas validadas por JSON Schema (o mesmo subconjunto já usado nos contratos da C360).
A tarefa devolve:
- os artefactos como ficheiros do dono (`/v1/files`);
- os metadados de proveniência: modelo, revisão, sha256, seed, parâmetros, licença, tempo e custo medidos.

Cada motor declara recursos (VRAM, RAM, duração) para o futuro escalonador de GPU. Sem motor instalado, o tipo devolve `unsupported_feature`.
