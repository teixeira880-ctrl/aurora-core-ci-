# Auditoria dos motores de cálculo

## Inventário real

| Motor | Função | Estado | Evidência |
|---|---|---|---|
| `server/compute.py` `concrete_volume` | Área × espessura × (1 + extra) em Decimal | **Único cálculo de engenharia em produção.** Correto em 6/6 vetores válidos; 10 inválidos rejeitados | EXEC (F09, S05) |
| Worker `table.*` | Operações exatas sobre tabelas (Fraction) | Funcional; não faz medição de obra | COD |
| Worker `science.eval` | Avaliador de expressões exatas | Funcional; sem limite de expoente e fora do isolamento (F18) | AGT |
| `engines/ifc` (.NET, GeometryGym) | Inventário de entidades, materiais, psets, unidades e extrusões | **Não mede.** `measurement_authorized=false` | EXEC 9/9 (F10) |
| `engines/dwg` (.NET, ACadSharp) | Inventário por layer, blocos e contornos de hatch | **Não mede** | EXEC, DWG sintético (F10) |

**Conclusão.** Para o ConstruPilot (plantas, CAD/BIM, medições, quantidades, orçamentos) **ainda não existe um motor de medição**. Existe uma fórmula e dois extratores de inventário bem construídos.

## Falhas na cadeia texto → motor

O motor em si está correto. O risco está na entrada.

| Etapa | Problema | Ref. |
|---|---|---|
| Parse pelo LLM | Devolve números nus, sem unidade | F02 |
| Ancoragem | Verifica só a presença: 18 mm → `thickness_cm=18` aceite (×10); "0,18 m" ancora 0, 0.18 e 18, pelo que a leitura `thickness_cm=0.18` (÷100) passa; demonstrado só ao nível da função | F02, `grounding_018m.txt` |
| Formato PT | "1.240,5" não é reconhecido | F08 |
| Plausibilidade | Espessura até 100 000 cm aceite | F09 |
| Rótulo | `deterministic: true` mesmo quando a entrada está errada | F02 |
| Saída | Sem arredondamento normalizado, sem hash de entrada e sem versão do motor | F09 |

## Requisitos para um motor de medição de nível comercial

1. **Unidades como tipo.** Toda a grandeza é `(Decimal, unidade)`. A conversão é feita pelo motor e nunca pelo LLM. O parse tem de devolver a unidade **lida no texto**, e a ancoragem verifica o par valor e unidade.
2. **Limites por domínio.** Lajes entre 8 e 60 cm, paredes entre 5 e 100 cm, configuráveis por organização. Fora do intervalo, a resposta é abstenção com pergunta ao utilizador.
3. **Proveniência.** Cada quantidade aponta para a origem: GUID IFC, handle DWG ou página e posição no PDF. Inclui também a regra de medição e a versão do motor.
4. **Regras de medição explícitas.** Por exemplo, descontar vãos acima de X m², com a norma ou o caderno de encargos parametrizável. Nunca são inferidas pelo LLM.
5. **Reprodutibilidade.** `input_hash` e `engine_version` produzem sempre o mesmo resultado. Os testes de ouro são versionados.
6. **Decimal de ponta a ponta.** No .NET, `decimal` em vez de `double` para quantidades finais (F10).
7. **Benchmarks B1 e B2** ([05](05-BENCHMARKS.md)) como gate de lançamento.

## Plano de construção do motor de medição IFC (primeiro alvo)

| Passo | Resultado | Aceitação |
|---|---|---|
| 1 | `IfcElementQuantity` (BaseQuantities) lido e exposto com proveniência | 100 % das quantidades declaradas no IFC aparecem com GUID |
| 2 | Volumes e áreas calculados por geometria de extrusão (já extraída) e comparados com as BaseQuantities | Diferença ≤ 0,5 % nas fixtures e em 10 IFC reais |
| 3 | Mapeamento para artigos de orçamento (tabela por organização) | Revisão humana obrigatória; a saída tem o estado `draft` |
| 4 | `measurement_authorized=true` apenas por classe validada | Gate B2 aprovado por classe |

O DWG vem depois do IFC. Sem semântica, a medição em DWG depende de convenções de layers por cliente. Mantém-se em inventário assistido até haver dados reais.
