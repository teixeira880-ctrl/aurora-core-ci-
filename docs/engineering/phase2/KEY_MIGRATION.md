# Migração de permissões das chaves (consequência do F03)

**Não alterar chaves reais sem confirmação do dono de cada chave.** A ferramenta só lê.

## O que mudou

- `orchestrate` deixou de conceder os âmbitos dos passos que executa. Cada passo exige o seu âmbito, segundo `authz.STEP_RULES`:
  - `chat` → `chat`
  - `concrete` → `calc`
  - `document`, `extract` e `table` → `documents`
  - `image` → `vision`
  - `plans` → `plans`
- Uma chave com lista de modelos explícita precisa de `aurora-vision` para analisar imagens. Uma lista vazia continua a significar «todos».

## Ferramenta

```bash
cp aurora_unified/data/keys.json /tmp/keys.copy.json
cp -r aurora_unified/data/usage /tmp/usage.copy
python -B aurora_unified/tools/key_migration_report.py --keys /tmp/keys.copy.json --usage /tmp/usage.copy        # texto
python -B aurora_unified/tools/key_migration_report.py --keys /tmp/keys.copy.json --usage /tmp/usage.copy --json # JSON
```

Veredictos por chave:
- `unaffected`: o uso observado continua autorizado.
- `needs_review`: o uso observado precisa de `missing_scopes` e/ou `missing_models`. A ferramenta mostra um `suggested_patch` mínimo e a evidência (passos e contagens).
- `unknown`: não há uso registado. **Não se sugere nada**, para não conceder privilégios por precaução.

## Garantias (teste `aurora_unified/tests/test_p2_key_migration.py`)

- Não escreve nos ficheiros lidos.
- Não imprime tokens nem hashes.
- Sem uso registado, não sugere permissões.
- Só considera passos com resposta 2xx. Um pedido já recusado antes da Fase II é mostrado como evidência, mas não gera sugestão.

## Procedimento recomendado

1. Correr a ferramenta sobre cópias dos ficheiros.
2. Rever cada `needs_review` com o dono da chave.
3. Aplicar o PATCH na administração apenas quando o uso for intencional.
4. Para chaves `unknown`, esperar por uso real ou pedir ao dono a lista de funções de que precisa.
