# Primeiro incremento funcional — revestimentos cerâmicos (estimativa por área)

Ramo: `claude/omega-ceramic-tiling` (`62d0532`), criado a partir de **`cf610bf`**. Estado: **EXPERIMENTAL, sem rota**.

## Porquê este incremento

O incremento foi escolhido com o Advisor, segundo quatro critérios:
- **Útil para o ConstruPilot:** quantificação de revestimentos cerâmicos é um pedido frequente.
- **Seguro:** é determinístico, usa só a biblioteca padrão, não depende de modelo nem de terceiros, e não precisa de revisão de licenças.
- **Não interfere com o Project Absolute:** só acrescenta ficheiros, não altera nenhum existente, não cria rota, entrada em `ROUTE_CLASS`, linha de `SPEC` nem registo no ledger.
- **Não depende dos bloqueios abertos:** nem de `pdf.search`, nem de `science`, nem de DWG/IFC ou OpenCV.

**Dependência declarada.** O motor reutiliza `aurora_unified/units.py` (tabela de unidades e conversões exatas), que pertence ao Gate B e ainda **não está aprovado**. Por isso o ramo parte de `cf610bf` e não de `main`. Foi criado com a autorização dada no pedido («implementa o incremento num ramo isolado»).

## Bloqueador estrutural, documentado e não contornado

Os motores ConstruPilot são da Etapa F. A Etapa C só começa depois da aprovação do Gate B. Ligar o motor a uma rota agora anteciparia etapas, e não foi feito.

A receita de ligação já está definida em `docs/engineering/phase2/WORKLOAD_ISOLATION.md` §3:
- `POST /v1/compute/tiling-estimate` no Core;
- entrada explícita em `ROUTE_CLASS` com a classe `compute`;
- teste de isolamento;
- entradas Decimal validadas (D-A4).

O contrato regista `"wired": false` e o plano de ligação.

## O que faz

Ficheiros:
- `aurora_unified/tiling.py` — motor `estimate()` e validador `verify()`;
- `aurora_unified/contracts/tiling_area_estimate.v1.json` — contrato v1.0.0;
- `aurora_unified/tests/test_omega_tiling.py` — testes.

Funcionamento:
- **Entradas tipadas, nunca texto livre:**
  - superfícies (pavimento ou parede), com aberturas a deduzir;
  - peça;
  - junta;
  - desperdício em %;
  - peças por caixa;
  - disposição (só `straight`).
- **Fórmulas** (área líquida, módulo, peças, caixas, área comprada):

  | Grandeza | Fórmula |
  |---|---|
  | Área líquida | Σ(a·b − aberturas) |
  | Módulo | (a+junta)(b+junta) |
  | Peças | ⌈área × (1+desp.) / módulo⌉, com um só arredondamento, sobre o total |
  | Caixas | ⌈peças / por caixa⌉ |
  | Área comprada | caixas × peças por caixa × área da peça |

- **Sem valores por omissão** para desperdício, junta, disposição ou peças por caixa. Quando falta um destes, o motor abstém-se com uma pergunta.
- **Números:** gramática ASCII estrita, ao estilo do F18 (ver `aurora_unified/worker.py`). «1,240», expoentes, sinais, sublinhados e dígitos não ASCII são recusados e nunca adivinhados. As unidades são obrigatórias e têm de ser de comprimento.
- **Faixas heurísticas** só produzem avisos. São heurísticas da Aurora, não norma. Os níveis regulamentar e de aprovação profissional ficam sempre `not_assessed`.
- **Validador independente.** Usa aritmética `Fraction`, uma tabela de unidades própria, áreas pela fórmula do laço (shoelace) e invariantes de desigualdade:
  - n·módulo ≥ necessidade > (n−1)·módulo;
  - o mesmo para as caixas;
  - a área comprada é igual a caixas × peças por caixa × área da peça.
  
  Se alguma verificação falhar, o motor abstém-se com `validation_failed`.

## Demonstração (execução real, sem simulação)

Pedido em `docs/aurora-omega/evidence/tiling_demo_request.json`, com resultado em `tiling_demo_result.json`:
- pavimento 2,40 × 1,85 m, menos base de duche 0,90 × 0,90 m;
- parede 2,40 × 2,20 m, menos janela 0,60 × 0,50 m;
- peça 60 × 30 cm, junta 2 mm, desperdício 10 %, 8 peças por caixa.

| Grandeza | Motor | Verificação à mão |
|---|---|---|
| Área líquida | 8,61 m² | 4,44 − 0,81 + 5,28 − 0,30 = 8,61 |
| Módulo | 0,181804 m² | 0,602 × 0,302 |
| Peças sem desperdício | 48 | 8,61 / 0,181804 = 47,36 → 48 |
| Peças | 53 | 9,471 / 0,181804 = 52,09 → 53 |
| Caixas | 7 | 53 / 8 = 6,6 → 7 |
| Área comprada | 10,08 m² | 7 × 8 × 0,18 |
| Validação independente | 10/10 verificações | — |

Sem o desperdício e sem a unidade da junta, o motor abstém-se com `missing_waste` (`tiling_demo_abstention.json`).

## Testes executados

| Suite | Python 3.13 | Python 3.12.3 |
|---|---|---|
| `test_omega_tiling.py` | 26/26 OK | 26/26 OK |
| `test_p2_*` (regressão do Gate B no mesmo ramo) | 96/96 OK | — |

A suite cobre:
- oráculos calculados à mão, incluindo a fronteira exata 24 peças que não pode passar a 25;
- invariância m/cm/mm/km e por extenso;
- orientação e ordem;
- monotonia: desperdício, área, junta, tamanho da peça e aberturas;
- 25 cadeias numéricas adversariais;
- limites rígidos;
- abstenções;
- pedidos malformados que nunca lançam exceção;
- avisos;
- deteção de resultados adulterados;
- independência do validador face a `units`/`Decimal`;
- coerência contrato ↔ código;
- verificação de que o motor não está ligado a nada.

## Limitações (também no contrato)

- É uma estimativa por área. `pieces_without_waste` é um **limite inferior**, que pressupõe o reaproveitamento de todas as sobras. O plano de corte e as perdas por superfície não são modelados.
- O desperdício é a margem que o utilizador indica para cortes e quebras. O motor não verifica se é suficiente.
- A posição e a sobreposição das aberturas não são verificadas.
- Não inclui cola, betume, rodapés, perfis nem mão de obra.
- As mensagens de abstenção estão em inglês, ao contrário de `calc_inputs.py`, que usa português. Traduzir antes de expor ao utilizador.
- O custo por pedido não foi medido.
- **Não é uma capacidade comercial validada.** Passar de EXPERIMENTAL exige ledger, rota e aprovação.
