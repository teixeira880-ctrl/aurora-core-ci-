# Avaliação de modelos: fase H

## Estado: **plano; nenhuma avaliação nova executada**
Não correu nenhum modelo nesta fase: sem GPU, sem pesos e sem autorização de custo. Não houve troca de modelo em produção nem treino pago.

**Não se afirma paridade com ChatGPT, Claude ou Gemini.** Nenhum benchmark comparável foi corrido contra esses sistemas.

## Resultados anteriores (com a sua classe)
| Resultado | Fonte | Classe |
|---|---|---|
| Reasoning Engine: teste primário em held-out **rejeitado** | `ops/bench/reason/PROTOCOL.md`, `docs/universal/evidence/reason/heldout/` | VERIFIED_REAL (CPU, modelos pequenos). Fica desligado (decisão 10; `test_p2_ceo_guards`) |
| Agente de ferramentas: held-out não superior | `docs/universal/evidence/agent/` | VERIFIED_REAL (CPU) |
| Benchmarks gerais (HumanEval, MBPP, etc.) com modelos pequenos | `ops/bench/general` | VERIFIED_REAL noutro ramo; os 5 testes do avaliador ficam ignorados aqui por falta de `BENCH_DATA` |
| "regressão 24/24" do `qwen4` e das variantes `aurora-4b-*` | commits do colaborador | PARTIALLY_VERIFIED, não reproduzido |

## Protocolo de exames congelados (a aplicar)
1. **Congelar** os conjuntos antes de ver resultados:
   - pt-PT geral;
   - construção (casos `c360_benchmark` e held-out da fase I);
   - matemática exata;
   - código;
   - segurança (pedidos a recusar).
   - Cifrar o manifesto e guardar o sha256, como já faz `ops/fase0` (`test_exame`).
2. **Candidatos:**
   - `qwen4` (após identificação);
   - `aurora-4b` e as variantes;
   - `qwen3:30b-a3b`;
   - `deepseek-r1:32b`;
   - os candidatos `COMMERCIAL_CONDITIONAL` do catálogo.
3. **Medidas:** exatidão por conjunto com intervalo de confiança, latência, VRAM e taxa de recusa correta e indevida.
4. **Regra de promoção:** um modelo só substitui o principal com uma **aprovação humana escrita**. No ciclo noturno faz-se com `ops/noturno/promover.sh` (decisão 7).
5. **Comparações externas:** só com o mesmo exame, as mesmas condições e as respostas guardadas. Caso contrário, não se publica nenhuma comparação.

Nota: `ops/fase0/test_exame.py::test_cifra_manifesto_e_abertura_controlada` falhava de forma intermitente. A causa foi encontrada nesta fase:
- procurava `b"Viga"` dentro de uma cifra Fernet de 2,5 MB em base64;
- essa sequência de 4 letras aparece por acaso com probabilidade de cerca de 14%;
- era portanto um falso positivo e não uma fuga de dados.

O teste passou a verificar que a cifra só tem caracteres base64url e que não contém JSON do exame. Ficou mais forte e não foi ignorado: 8/8 depois da correção.
