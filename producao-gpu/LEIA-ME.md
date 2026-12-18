# Aurora em produção — fotografia de 11/12/2026 (03:44, hora de Paris)

Cópia exata do que está a correr na GPU Scaleway (H100), tirada do próprio servidor, **sem segredos**.

| Pasta | O que é |
|---|---|
| `opt-aurora-core/` | `/opt/aurora/core`: gateway (`aurora_unified/`), core (`server/`), motores, configuração |
| `systemd/` | serviços `aurora-*` e configuração do Ollama (contexto 64k, cache KV q8, flash attention) |
| `etc-aurora/aurora.env.sem-segredos` | variáveis de ambiente; chaves e tokens substituídos por `***` |
| `MODELOS.txt` | modelos instalados no Ollama e os que estão em uso |

Estado nesta data:
- Modelo principal e de raciocínio: **qwen4** (Qwen4-35B-A3B); passos rápidos: aurora-4b; visão: qwen2.5vl:7b.
- Contexto 65 536 tokens; respostas até 4 096 tokens; pedidos até ~200 000 caracteres.
- Imagens e ficheiros nas rotas `/v1/chat/completions` e `/v1/messages` (`aurora_unified/visao_chat.py`).
- DWG lido localmente (LibreDWG → DXF, `aurora_unified/dwg_libredwg.py`); RVT/RFA pela Autodesk APS.
- Regressão: 24/24.

Excluídos de propósito: ambientes Python, dados, registos, pesos de modelos, cópias de segurança `*.antes*` e qualquer ficheiro de chaves.
A app (telemóvel e PC) está em `apps/aurora-chat/` (versão 1.19.0 publicada no porteiro).
