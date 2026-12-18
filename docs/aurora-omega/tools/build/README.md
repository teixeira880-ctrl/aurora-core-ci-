# Geradores do catálogo (histórico)

Scripts que produziram `catalog/technologies.json`, aplicados uma vez e por esta ordem:

1. `build_prod_catalog.py`: entradas curadas da instalação atual (nível 0).
2. `catalog_tool.py import-sbom`: dependências Python (`pypi-*`) a partir dos SBOM.
3. `build_model_candidates.py`: 118 modelos candidatos (níveis 1–3).
4. `build_lib_candidates.py`: 78 bibliotecas e ferramentas candidatas.
5. `patch_checkpoint3.py`: correções da revisão do Advisor (modelos-base, Mistral Large 4, afirmações não verificadas, domínios numerados, campos em falta).

Ficam no repositório porque contêm as regras de classificação. Não são idempotentes: o JSON é a fonte de verdade. Alterações futuras fazem-se no JSON ou num novo script de correção.
6. `patch_checkpoint4.py`: componente ERNIE do PaddleOCR-VL e aviso de código remoto.
7. `patch_checkpoint5.py`: modelos-base do nível 0 e varrimento de fichas e `config.json` (`tools/card_sweep.py`).
