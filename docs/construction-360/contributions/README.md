# Contribuições profissionais (Construction Lab)

Este mecanismo permite ao responsável pelo Construction Lab, e a outros profissionais, contribuir com experiência prática. Cada contribuição é convertida em **dados estruturados, testes e regras verificáveis**. O código está em `aurora_unified/contributions.py`.

## Como contribuir
1. Copiar um dos ficheiros em `examples/` (todos são **fictícios**) e preencher:
   - `id`, `date` e `contributor` (nome e função);
   - `basis`: `individual_experience` ou `company_practice`;
   - `scope`: especialidade, obra, material, contrato, país, metodologia, norma ou fabricante.
2. Escolher o `type`:

| Tipo | Converte-se em | Regra |
|---|---|---|
| `measurement_rule` | perfil de medição | Só é aplicado quando um pedido indica explicitamente essa metodologia. Nunca é aplicado por defeito. |
| `frequent_error` | caso de teste em que o motor tem de se abster | O teste falha se o motor aceitar o erro. |
| `real_case` | caso de benchmark com `origin: real` | Exige autorização (quem, referência, data), anonimização e um validador diferente do contribuidor. |
| `pathology`, `procedure`, `execution_method`, `experience` | entrada de conhecimento | Classe `professional` ou `practice`. Fica sempre `unreviewed`, não vinculativa e marcada como "não é norma". |
| `result_validation` | registo de revisão de uma execução | Fica registado, mas não autoriza nada por si. |

3. Validar a contribuição, por exemplo: `python -c "import json,contributions as c; print(c.convert(json.load(open('f.json'))))"`, executado em `aurora_unified/`.

## Princípios
- **A experiência individual não se mistura com normas.** O campo `basis` e a limitação "não é norma, não é universal" acompanham sempre o artefacto.
- **Uma entrada passa a `expert_reviewed`** só com 2 revisões favoráveis de pessoas diferentes do contribuidor: `knowledge_store.Store.add_contribution` guarda a entrada e `Store.review` regista as revisões (testado em `tests/test_omega_contributions.py`).
- **Casos reais:** sem dados de clientes, moradas nem dados pessoais.
- **Licença das contribuições:** os termos em que as contribuições ficam na Aurora têm de ser registados pelo proprietário. **Por decidir.**
