# Auditoria integral do repositório — Fase I

Data: 11/12/2026. Referências remotas atualizadas (`git fetch --all --prune`) antes da análise.

## Inventário de ramos (por data do último commit)
| Ramo | Último commit | À frente do `main` | Ficheiros alterados vs `main` | Natureza |
|---|---|---|---|---|
| `review/auditoria-construction-2026-12-04` (PR #3) | 11/12 `300c829` no inventário; `c999904` depois de mais 2 commits (app 1.19.1, instalador Windows), integrados em `72db360` | 188 (+2) | 472 | produção + voz própria |
| `producao/2026-12-11` | 11/12 `bbbf1bc` | 184 | 889 | fotografia da produção (GPU Scaleway) |
| `claude/aurora-intelligence` | 09/12 `adf0589` | 219 | 1044 | inteligência, segurança, avaliação |
| `claude/cerebro-qwen38` (PR #5) | 09/12 `8d37624` | 166 | 826 | integração de PRs + treino Aurora-27B |
| `claude/integration-prs` | 09/12 `3c96242` | 163 | 817 | integração dos PRs #1, #3 e #4 |
| `claude/aurora-universal` | 09/12 `f881404` | 70 | 361 | chat universal, streaming |
| `docs/collaborator-onboarding-2026-12-08` (PR #4) | 08/12 | 1 | 1 | documentação |
| `integration/aurora-unified-1.0` | 06/12 `a1f65db` | 57 | 243 | gates de integração |
| `claude/zealous-hawking-hiq6uw` | 05/12 `c828445` | — | — | Construction 360 + Omega (contém os ramos C360/omega) |
| `claude/construction-360` (PR #2), `claude/omega-*`, `claude/gate-b-closure` (PR #1), `engineering/project-absolute-phase2`, `audit/project-absolute`, `research/kaggle-lab` | 03–04/12 | — | — | linhas anteriores, todas contidas no Genesis |
| `main`, `specialization/construction-lab` | 03/12 `ac6ce63` | 0 | 0 | importação auditada original |

## Constatações
1. **Duas linhas divergiram a 08/12** (`4b4b53b`) e evoluíram em paralelo durante 3 dias: 100 commits na produção e 135 na inteligência. Só 5 ficheiros foram alterados nos dois lados. A integração foi possível com 2 conflitos textuais e foi feita (`BRANCH_INTEGRATION_MAP.md`).
2. **O `main` está 8 dias atrás de tudo.** Nenhum dos 5 PRs foi integrado. Toda a capacidade real está fora do `main`. Uma auditoria só ao `main` concluiria erradamente que quase tudo falta.
3. **Código em produção ≠ código no repositório** (constatação S1 em `SECURITY_AUDIT.md`).
4. **Testes desatualizados pela produção**: 2 testes não acompanharam alterações de código, ambos corrigidos no Genesis:
   - teste OCR (timeout de 15 s para 30 s);
   - teste 3D (poluição de estado entre testes).
5. **Testes intermitentes**:
   - o ensaio de clone falhou 1 vez em 3 na linha de base da produção;
   - `ops/fase0/test_exame.py`: falso positivo ~15% (`evidence/regress_66fee1a/pytest.txt`).
6. **Testes que exigem um ambiente que este contentor não tem**:
   - `ops/treino_factual/test_merge_lora` precisa de torch;
   - `tools/selector_test.py` precisa de um servidor ativo;
   - `test_rc_creative` precisa de OpenCV;
   - a suíte do Supervisor precisa de um Ollama simulado.
7. **Evidências dos colaboradores não reproduzidas**: "regressão 24/24", "instalado: teste passou" e "Excel por ACAO confirmado com o Qwen4" exigem a GPU de produção. Estão classificadas como PARTIALLY_VERIFIED.

## Classificação por capacidade
Ver `CAPABILITY_MATRIX.md`; as capacidades existentes estão em `EXISTING_FUNCTIONALITIES.md` e as que faltam em `MISSING_FUNCTIONALITIES.md`.

## Duplicações identificadas
- **Leitura de DXF/DWG**:
  - `dwg_libredwg.py` (produção);
  - leitor DXF da C360 (`plans`);
  - `tools/dwg2json`.

  Precisam de uma interface única antes de crescerem.
- **Modos de inteligência**: o Model Router medido (`router.py`, inteligência) e a escolha híbrida por heurística (`config.modelo_resposta`, produção) fazem a mesma coisa de formas diferentes. O router não mostrou ganho medido e a heurística da produção não foi medida contra uma alternativa.
- **Agentes**:
  - `agent.py`: ferramentas determinísticas, experimental;
  - agente do telemóvel: ações no dispositivo, produção;
  - extras `agente`.

  Têm objetivos diferentes e nenhum contrato comum.
- **Memória**: o worker (`memory`) e a memória semântica (bge-m3, desligada) estão no mesmo módulo, o que é correto. A app também guarda dados no aparelho. As fronteiras não estão documentadas.
