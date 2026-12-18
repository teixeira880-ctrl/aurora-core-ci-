# Aurora Model Registry — arquitetura

Estado: **desenho**. Nada disto foi implementado nem testado nesta fase.

## 1. Estado atual

O mapa de aliases de modelos está repetido em quatro ficheiros:

| Ficheiro | Conteúdo |
|---|---|
| `server/main.py:45-48` | `MODELS = {"aurora-fast": "granite3.3:2b", "aurora-pro": "qwen3:4b-instruct-2507-q4_K_M"}` (usado no pedido) |
| `server/admin_api.py:315` | o mesmo mapa, devolvido no estado administrativo |
| `gateway/gateway_app.py:22` | o mesmo mapa, no gateway |
| `aurora_unified/config.py:43` | `CORE_ALIASES`, marcado como `# informational` |

Há ainda três fontes paralelas:

- `models/manifest.json` regista tags, bytes e digests observados no Acer, mas não define aliases.
- O contrato de computação, no commit `185b779` do ramo `engineering/project-absolute-phase2` (`server/compute_resources.py:28`, `DEFAULT_MODELS`), tem a sua própria lista de aliases: `aurora-fast`, `aurora-pro`, `aurora-embed-m3` e `aurora-vision`. Fica **pendente da decisão do Gate B** e não existe neste ramo.
- `catalog/technologies.json` guarda o estado de licença de cada modelo.

Consequência: mudar um modelo exige editar quatro sítios, e nada impede um alias de apontar para um modelo sem licença aprovada.

## 2. Proposta

Um único ficheiro de dados, `models/registry.json`, lido por todos os componentes e validado no arranque e no CI.

```json
{
 "schema_version": 1,
 "aliases": {
  "aurora-fast": {"catalog_id": "granite-3.3-2b-instruct", "serving": {"backend_kind": "ollama", "tag": "granite3.3:2b", "digest": "07bd1f17…"},
                  "tasks": ["chat"], "context_tokens_verified": null, "rollback_to": null}
 },
 "installed": [{"catalog_id": "…", "tag": "…", "digest": "…", "bytes": 0, "installed_utc": "…", "by": "operator"}],
 "history": [{"utc": "…", "alias": "aurora-pro", "from": "…", "to": "…", "approval_document": "…"}]
}
```

**Chave única:** `catalog_id`. Liga o catálogo, o manifesto de produção, o registo de modelos, as linhas de capacidade e os backends de computação.

**Instalação e atualização:** feitas por um operador, nunca pelo servidor em tempo de pedido. A sequência é:

1. `pull` para staging;
2. verificar o digest;
3. smoke test;
4. registar em `installed`;
5. mudar o alias, com entrada em `history`.

**Rollback:** o alias anterior fica em `rollback_to` até ser explicitamente libertado. O rollback é uma mudança de alias e não reinstala nada.

**VRAM:** o registo não guarda estimativas. O campo `measured_vram_mb` só é preenchido pela execução de benchmark (`BENCHMARK_PLAN.md`) e regista o dispositivo e a quantização usados.

**Licenças e benchmarks:** são lidos do catálogo e do registo de benchmarks pela chave `catalog_id`. Não se copiam.

## 3. Invariantes (a escrever como testes antes da implementação)

1. Os quatro ficheiros da secção 1 deixam de ter literais de modelos. Um teste falha se aparecer `granite3.3` ou `qwen3:` fora de `models/registry.json` e dos testes.
2. Um alias só é encaminhável se o seu `catalog_id`:
   - estiver em `COMMERCIAL_APPROVED` ou `COMMERCIAL_CONDITIONAL`;
   - tiver `approval.document` preenchido.
   Caso contrário, o arranque recusa a configuração e mantém a anterior, como faz o contrato de computação com `config_error`.
3. O digest em uso tem de ser igual ao digest registado. Uma divergência põe a capacidade em `DEGRADED`.
4. A troca de alias e o rollback são atómicos (escrita para ficheiro temporário e depois `rename`) e ficam registados em `history`.
5. Nenhum peso de modelo entra no Git. Um teste rejeita ficheiros `*.gguf`, `*.safetensors` e `*.bin` com mais de 1 MB no repositório.

## 4. Não validado

- Contexto efetivo de cada alias (`registry.py` já diz "effective context unverified").
- VRAM medida.
- Comportamento do rollback com o Guardian ocupado.

## 5. Decisões do proprietário

- Aprovar documentalmente as licenças dos 9 modelos instalados. Todos estão em `COMMERCIAL_CONDITIONAL` e sem documento; ver `LICENSE_REGISTER.md`.
- Decidir se o registo vive no Core (`server/`) ou na Unified (`aurora_unified/`). Recomendação: no Core, lido pela Unified em modo só leitura, porque é o Core que executa a inferência.
