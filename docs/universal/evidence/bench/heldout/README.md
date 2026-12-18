# Held-out — protocolo general-v4 (inferência real em CPU)

- **Braços, modelos e runtime:** iguais aos da calibração (`../calib/README.md`). `direct-fast` = granite3.3:2b Q4_K_M; `direct-pro` = Qwen3-4B Q4_K_M com /no_think; adaptador de desenvolvimento llama-cpp-python num contentor com 4 vCPU. Não é o runtime de produção.
- **Amostra:** `ops/bench/general/sample_heldout.json`, 60 itens por suíte, sem sobreposição com a calibração. Foi corrida uma só vez, sem reinícios: o script admite até três tentativas, mas `heldout_bench.out` mostra uma única passagem, sem erros. Usou o protocolo e o avaliador congelados (hashes em `../calib/grader_sha256.txt`, verificados antes da análise).
- **Completude:** 360/360 registos por braço, sem duplicados, sem erros por responder, sem timeouts nem erros de recursos no código, tanto nas notas gravadas (`check_complete.json`) como na re-avaliação com o CPU livre (`check_complete_regraded.json`).
- **Resultados por suíte:** `report_heldout.json`.

| Suíte | fast | pro | McNemar p |
|---|---|---|---|
| arc_challenge | 0,700 | 0,817 | 0,065 |
| gsm8k | 0,783 | 0,833 | 0,58 |
| gsm8k_exact | 0,533 | 0,800 | 0,0004 |
| humaneval | 0,433 | 0,750 | 0,0001 |
| mbpp | 0,517 | 0,717 | 0,0018 |
| mmlu | 0,567 | 0,600 | 0,83 |

## Tabela de rotas

Os caminhos em `evidence` (calibração e held-out) foram reescritos à mão depois da construção. O script grava caminhos absolutos do scratchpad. O conteúdo das decisões não mudou.

### Decisão (`route_build.json`, `aurora_unified/data/route_table.json`)

Regra pré-registada: uma categoria só sai da base aurora-pro se, na calibração, outro alvo for melhor com McNemar emparelhado p < 0,05. Nenhum alvo cumpriu a regra. A faixa exata para matemática teve 53/60 contra 55/60 do aurora-pro (p = 0,625). Todas as rotas ficam no aurora-pro, com o aurora-fast como alternativa.

No held-out, o router (= aurora-pro) acertou 223/300, ou 0,743 [0,691; 0,790]. O aurora-fast acertou 180/300, ou 0,600, com McNemar p < 0,0001. Os itens de matemática da rota são do gsm8k, sem o gsm8k_exact.

**Limites:** dois modelos pequenos, CPU, n = 60 por suíte e um único contentor. O resultado confirma a ordem pro > fast. Não mostra ganho do router sobre o aurora-pro, nem permite comparação com outros sistemas.
