<!-- gerado por docs/construction-360/plans/make_flow_v2_example.py a partir da fixture sintética de tests/test_omega_flow_v2.py; os execution ids mudam em cada execução -->
# Relatório ConstruPilot (fluxo v2): EXPERIMENTAL

Estado: **completed_exploratory**. Nenhum resultado está autorizado para uso a jusante; a confirmação humana não é validação profissional.

| Passo | Tipo | Motor | Estado de validação | Evidência | Limitações |
|---|---|---|---|---|---|
| projeto | manual | — | declared_by_user | {"reference": "planta fictícia (fixture sintética)", "file_sha256": "3ec3390dc4311a7ba933f6c1551773888debafbe25b343e6f29d5d201168c3cd"} | — |
| parametros_interpretacao | manual | — | declared_by_user | {"layer_roles": {"A-MURO": "wall", "A-AREA": "room", "A-TEXTO": "label", "A-PORTA": "door", "A-JANELA": "window", "A-COTA": "dimension"}, "wall_thickness": {"mi | — |
| interpretacao | automatic | plans.dxf.analysis 0.2.0 | experimental_self_verified | {"execution_id": "exe_eb3de25382d5475ba9ea", "result_class": "exploratory", "self_verification": true} | candidates are heuristics on a synthetic-tested reader: every room, wall and opening must be confirmed by a person; walls only from parallel LINE pairs (no poly |
| confirmacao_elementos | human | — | human_confirmed_recorded | {"digest": "sha256:78c6021a5039e39950c8bdecb1ff8e02aa9518367ef5eff21cfd437b7aa7dc50", "by": "executor (synthetic case)", "role": null, "acknowledged_dimension_i | — |
| dados_declarados | manual | — | declared_by_user | {"source": {"kind": "user_measurement", "reference": "medição no local (fixture)"}, "rooms": ["8E", "8F"]} | — |
| atribuicao_vaos_8E | manual | — | declared_by_user | {"room": "8E", "opening_handles": ["9C"], "proposed": ["9C"], "agreement": "matches_proposal", "only_declared": [], "only_proposed": []} | — |
| geometria_8E | automatic | plans.dxf.analysis 0.2.0 | assembled_from_confirmed_and_declared_inputs | {"room": "8E", "label": "SALA", "outline_from": "confirmed plan polyline", "openings_width_from": "plan block extents", "openings_assignment_from": "atribuicao_ | — |
| medicoes_8E | automatic | construction.room.measurements 0.1.0 | experimental_self_verified | {"execution_id": "exe_6f15d8a6927344c888ef", "result_class": "exploratory", "self_verification": true} | flat ceiling only: ceiling area = floor area (sloped/vaulted ceilings not modelled); walls are vertical, one height for the whole room |
| materiais_8E | manual | — | declared_by_user | [{"id": "tinta", "product": "tinta", "source": {"kind": "manufacturer_datasheet", "reference": "ficha FICTÍCIA de teste"}}] | — |
| precos_8E | manual | — | declared_by_user | unit prices and VAT declared by the user; Aurora supplies no prices | — |
| quantidades_8E | automatic | construction.coverings.consumption 0.3.0 | experimental_self_verified | {"execution_id": "exe_456cd8cb82354a638eba", "result_class": "exploratory", "self_verification": true} | flat ceiling only: ceiling area = floor area (sloped/vaulted ceilings not modelled); walls are vertical, one height for the whole room |
| atribuicao_vaos_8F | manual | — | declared_by_user | {"room": "8F", "opening_handles": ["9E"], "proposed": ["9E"], "agreement": "matches_proposal", "only_declared": [], "only_proposed": []} | — |
| geometria_8F | automatic | plans.dxf.analysis 0.2.0 | assembled_from_confirmed_and_declared_inputs | {"room": "8F", "label": "QUARTO", "outline_from": "confirmed plan polyline", "openings_width_from": "plan block extents", "openings_assignment_from": "atribuica | — |
| medicoes_8F | automatic | construction.room.measurements 0.1.0 | experimental_self_verified | {"execution_id": "exe_8be0c513d44f45c4b69c", "result_class": "exploratory", "self_verification": true} | flat ceiling only: ceiling area = floor area (sloped/vaulted ceilings not modelled); walls are vertical, one height for the whole room |
| quantidades_pilares | automatic | construction.formwork.contact_area 0.1.0 | experimental_self_verified | {"execution_id": "exe_e2742b5a55f545febdc2", "result_class": "exploratory", "self_verification": true} | rectangular elements only (circular columns, tapered or curved elements not modelled); which faces are formed, and any side-height reduction, are declared by th |
| orcamento | automatic | construction.coverings.consumption | arithmetic_of_declared_prices | [{"room": "8E", "totals": {"ht": "40.00", "vat": "9.20", "ttc": "49.20"}}] | — |
| verificacao | automatic | — | experimental_self_verified | {"engine_steps": 5, "all_self_verified": true, "downstream_allowed": false} | — |
| relatorio | automatic | — | generated | report_md(trace) | — |

## Divisão 8E (SALA)
- Área de pavimento: 21.280000 m²; paredes brutas 48.880000 m²; paredes líquidas 47.280000 m²
- tinta (walls): 47.280000 → com desperdício 9.928800 l; embalagens 2

## Divisão 8F (QUARTO)
- Área de pavimento: 20.720000 m²; paredes brutas 48.360000 m²; paredes líquidas 47.160000 m²
- Motor adicional pilares (construction.formwork.contact_area): ver trace
