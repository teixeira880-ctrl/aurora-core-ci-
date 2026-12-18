# Checkpoint — Genesis, lote 1 (Fase I)

- **Ramo:** `integration/aurora-genesis-1.0`.
- **Base:** `bbbf1bc` (`producao/2026-12-11`).
- **Último commit de código:** `af89250`. Este documento entra no commit seguinte, que só tem documentação.
- **Verificação de ramos (11/12, 12:18 UTC):** `git ls-remote --heads origin` devolveu 20 ramos; para todos, `git merge-base --is-ancestor <sha> af89250` é verdadeiro, incluindo `review/auditoria-construction-2026-12-04` em `c999904`.

## Feito
1. Atualizei as referências remotas e fiz o inventário dos 19 ramos e 5 PRs (`FULL_REPOSITORY_AUDIT.md`).
2. Consultei o Advisor sobre a estratégia antes de integrar (orientação, não revisão independente).
3. Criei o ramo isolado e registei a linha de base da produção: `evidence/regress_bbbf1bc/`.
4. Integrei incrementalmente: review → cerebro → intelligence → zealous-hawking → kaggle-lab → review +2 (`BRANCH_INTEGRATION_MAP.md`). Houve regressão completa depois de cada merge de código. Depois do `kaggle-lab` (só documentos) correu só a suíte do laboratório. Depois do `72db360` (só ficheiros do cliente) não ficou registo de regressão própria; está coberto pela regressão completa em `af89250`.
5. Correções:
   - dentro dos extras, o modelo de IA respeita a lista de modelos da chave, incluindo os modelos híbridos (a lista de motores ainda não: S10);
   - testes desatualizados (OCR, 3D);
   - pesquisa web desligada por defeito;
   - TOCTOU da quota diária, com teste que falha sem a correção;
   - manifesto de integridade regenerado;
   - extras deixam de engolir recusas de autorização (403), também presente na produção (`af89250`);
   - `/v1/tasks` volta a aceitar pedidos de 3D e outros extras (`af89250`).
6. Escrevi os 23 documentos desta pasta.

## Regressão final (`af89250`; evidência em `evidence/regress_af89250/`)
| Suíte | Resultado |
|---|---|
| Unified | 554 OK (8 ignorados) |
| `ops` | `test_extras` 31 OK; aps_md 15, btp 19, construction 91, design 2, file_readers 15, guardian_stream 5, image_fallback 3, kb 8, tigris 2, cerebro 3: OK |
| Bancos | agente 2, raciocínio 6, geral 18, sandbox 14: OK |
| Gate B | 94/94, 10/10, 14/14, 5/5, canais OK |
| Linha de base | ensaio de clone, buffered_sse, revocation, admin_auth, phase2_units, build_ifc e build_dwg OK; lab 97 com 1 erro (`cv2`) — ver nota |
| pytest (`fase0`, `regressao`, `porteiro`, escadas) | 33 OK; 1 teste intermitente cuja causa é conhecida (falso positivo ≈ 15 %) |

**Nota sobre o laboratório:** O laboratório depende de um `.runtime` (python.wasm e wasmtime, fora do git) copiado de outra árvore de trabalho; num clone limpo dá 89 testes com 31 erros.

**Falhas de ambiente, não do código:**
- lab `test_rc_creative` (falta `cv2`);
- `ops/treino_factual/test_merge_lora` (falta `torch`);
- `tools/selector_test.py` (precisa de um servidor ativo);
- supervisor (precisa de `FAKE_OLLAMA`).

**Não executado:**
- nenhuma inferência real nesta ronda;
- nada na GPU, no Acer nem no Windows;
- nenhuma alteração a servidores.

## Pendente
- Revisão independente: GEN-1 a GEN-6.
- `sha256sum -c ops/integrity_manifest.sha256` em `af89250`: OK.
- O rollback por `git revert` não foi testado.
- Achados abertos S10 (lista de motores) e S11 (visão no chat por patch): `SECURITY_AUDIT.md`.
- Decisões do proprietário: `FINAL_VERDICT.md`.
- Os ramos dos colaboradores continuam a avançar. Durante este lote o PR #3 recebeu mais 2 commits (app 1.19.1 e instalador Windows 1.19.0, só ficheiros do cliente), que já foram integrados sem conflitos. O próximo lote deve começar por `git fetch`.
