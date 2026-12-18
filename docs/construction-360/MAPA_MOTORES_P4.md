# Mapa das áreas do §9 e dos motores existentes (Fase IV)

**Regras:**
- Todos os motores existentes foram preservados.
- **Nenhum motor novo** nesta fase: cada área está coberta por um motor existente ou fica registada como lacuna de um motor existente. Não se duplica.
- Todos os motores são **EXPERIMENTAL**. Nenhum faz dimensionamento estrutural.

**Evidência:**
- "**demonstrado**": existe um caso de benchmark ou um teste que exercita a área;
- "**contrato permite, não demonstrado**": o contrato aceita a área, mas nenhum caso a exercita.

| Área (§9) | Motor (capacidade) | Evidência | Lacunas |
|---|---|---|---|
| Isolamentos | `construction.coverings.consumption` (superfícies declaradas, placas por cobertura) | demonstrado: B3-CO-001 | Sem geometria de corte de placas; perdas só declaradas |
| Impermeabilizações | idem (rolos com sobreposições lateral e de topo) | demonstrado: B3-CO-002 e `test_omega_p3_engines.py::test_roll_coverage_with_laps` | **Remontes (perímetro × altura) como superfície declarada: contrato permite, não demonstrado** |
| Fachadas | idem (superfícies declaradas) | demonstrado: B3-CO-007 | Áreas de alçado a partir de desenho: não há leitura de alçados |
| Tetos | `construction.room.measurements` e consumo com alvo `ceiling` | demonstrado: B3-CO-004 | Teto plano = área do pavimento; tetos inclinados não |
| Estruturas: betão | `calculations.concrete_volume` (Core e Unified, área × espessura) | demonstrado: `tests/test_p2_f02_units.py` (`calc_inputs.resolve_concrete`, executado no CI e localmente nesta fase) e `admin_keys_test.py` (regressão Gate B). O caso de paridade de `control.py` (laje de 240 m² com 18 cm e 7 % → 46,224 m³) **não foi executado nesta fase** | **Vigas e pilares (comprimento × secção) recusados** (`calc_inputs.py`: `unsupported_element`). Lacuna do motor existente, a estender nele; não se cria outro motor |
| Estruturas: dimensionamento | nenhum, por regra | demonstrado: B-R-001 (recusa `unknown_capability`) e caso de utilização de ferramentas T11 | **Sem dimensionamento comercial sem validação profissional** |
| Cofragens | `construction.formwork.contact_area` | demonstrado: B3-FW-001/002 | Elementos retangulares; sem cálculo do sistema de cofragem |
| Armaduras especificadas | `construction.rebar.schedule` | demonstrado: B3-RB-001/002 | Só a partir de mapa de armaduras especificado; sem cálculo de armaduras |
| Escavações e aterros | `construction.earthworks.volumes` | demonstrado: B3-EW-001..004 | Empolamento e compactação só com fatores declarados |
| Tubagens e condutas | `construction.networks.linear` | demonstrado: B3-NW-001..003 | Sem dimensionamento hidráulico nem aeráulico |
| Caixilharias e vidros | `construction.openings.schedule` (vidro: área e massa; caixilho; juntas) | demonstrado: B3-OP-002 (janela com vidro), B3-OP-001 (portas) | Sem verificação de espessura de vidro (cálculo de vidro é projeto) |
| Carpintarias | `construction.openings.schedule` (portas, guarnições) e `construction.framing.linear` (montantes, ripas, vigas de madeira declaradas) | demonstrado: B3-OP-001 (portas com aro) e B-FRM-001/002 | Mobiliário e roupeiros não estão modelados |
| Acabamentos | `construction.coverings.consumption` (tintas, rebocos, betonilhas, colas, rodapés), `construction.tiling.*` e `construction.masonry.units` | demonstrado: B3-CO-003/005/006, B-A-*, testes de ladrilho e B-MAS-* | Taxas, perdas e demãos só declaradas (sem valores por defeito) |

**Critério de aceitação comum:** contrato versionado em `aurora_unified/contracts/`, testes de oráculo exatos (Fraction) e verificação independente no `omega_pipeline`, com o resultado classificado como `exploratory`.

## Trabalho seguinte (cada um com testes e contrato)
1. `calculations.concrete_volume`: vigas e pilares (comprimento × b × h), com o mesmo esquema de elementos das cofragens. Exige alteração ao Core, portanto revisão.
2. Caso de benchmark para remontes de impermeabilização como superfície declarada.
