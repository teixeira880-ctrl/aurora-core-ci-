# Proposta: rotas da API para transcrição de voz e geração de documentos

Estado: **PROPOSTA, não implementada.** Os motores já existem (`aurora_unified/stt.py` e `aurora_unified/office_writer.py`) e têm testes. As rotas só entram depois de:
- o Gate B, os testes de UI, o ensaio de clone e os e2e reais passarem no ramo de inteligência;
- o proprietário decidir os pontos D1 a D5.

## Rotas propostas

| Rota | Scope | Corpo | Resposta |
|---|---|---|---|
| `POST /v1/audio/transcriptions` | `audio` (novo) | `{"file_id"}` de `/v1/files` ou `{"data_base64", "filename"}`; `language` (por omissão `pt`) | `{"text", "language", "audio_seconds", "segments", "engine"}` |
| `POST /v1/documents/generate` | `generate` (novo) | `{"format": "docx"\|"xlsx"\|"pptx", "spec": {...}}` | Registo de `/v1/files` (`file-…`, `filename`, `bytes`), com o ficheiro guardado no espaço do dono |

### Transcrição (`/v1/audio/transcriptions`)

- **Execução:** chama a operação do worker `audio.transcribe` num processo isolado, com a classe de lock `audio`.
- **Lane do gateway:** `lane.worker`. O STT não usa a GPU.
- **Erros:**
  - WAV inválido → 422;
  - motor ausente → 503 `engine_unavailable`, nunca texto inventado.
- **Limites:** 60 s de áudio e 8 MiB.

### Geração de documentos (`/v1/documents/generate`)

- **Execução:** no próprio gateway. Só usa stdlib e corre em `asyncio.to_thread`.
- **Erros:** especificação inválida → 400 com a mensagem do `SpecError`.
- **Gravação:** o ficheiro é guardado com `filestore.put(owner, …)`, que já isola por dono.

## Integração no chat (passo seguinte, não incluído nesta proposta)

- O modelo propõe uma especificação JSON.
- O gateway valida-a com o mesmo `office_writer`, gera o ficheiro e devolve uma ligação `/v1/files/{id}/content` na mensagem.
- A especificação vem do modelo e pode refletir documentos do utilizador, por isso é tratada como não fiável. É essa a razão para v1 não ter fórmulas, hiperligações nem relações externas.

## Decisões do proprietário

| # | Decisão | Proposta do executor |
|---|---|---|
| D1 | Novos scopes `audio` e `generate` | Fora de `DEFAULT_SCOPES`; concedidos explicitamente por chave ou conta |
| D2 | Instalar faster-whisper e o modelo no worker do Acer | Só depois de resolver a licença de PyAV/x264/x265 (`AURORA_LICENSE_AUDIT.md`); alternativa: CTranslate2 direto, sem PyAV |
| D3 | Língua avaliada | Hoje só pt-BR (FLEURS). Para pt-PT falta um conjunto com licença verificada. O Common Voice exige conta, que é uma ação externa |
| D4 | Abertura no Microsoft Office | Não verificada. Pedir uma verificação manual num Windows com Office antes de declarar a capacidade concluída |
| D5 | Limites | 60 s de áudio; 2 M caracteres, 200 000 células e 200 diapositivos por documento |

## Listas a atualizar quando as rotas entrarem

- `aua_defs.SCOPES` e os rótulos: o `keystore` descarta em silêncio scopes desconhecidos.
- `channels.py:217`, `control.py:204` e `tools/key_migration_report.py`.
- Teste de cobertura F03.
- `KIND_SCOPE`, se `.wav` passar a ser um tipo de ficheiro reconhecido.
