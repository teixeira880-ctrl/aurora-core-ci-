# Cérebro Aurora — plano (Aurora Pro + Aurora Flash)

Objetivo: um só «cérebro» Aurora com dois tamanhos, treinado com o melhor do 30B, do DeepSeek-R1 e da base de
conhecimento verificada, e que **só substitui os modelos atuais quando ganha nos exames**.

## Arquitetura final
| Nome | Base | Uso | Como responde |
|---|---|---|---|
| **Aurora Pro** | Qwen3-32B (dois modos: rápido / raciocínio) + LoRA Aurora | perguntas técnicas, científicas, cálculos, análise | modo rápido por omissão; raciocínio (`/think`) nas perguntas difíceis |
| **Aurora Flash** | Qwen3-4B + LoRA Aurora (destilado do Pro) | conversa, texto, passos internos | sempre rápido |

Sempre à volta do modelo: base de conhecimento (valores oficiais), motores de cálculo determinísticos, memória por utilizador
e verificação de números — é isto que permite à Aurora ser melhor do que um modelo «nu» no domínio dela.

## Como o conhecimento é copiado (destilação «melhor de»)
1. **Perguntas**: geradas por tema e língua + perguntas reais de produção (`/var/lib/aurora/data/destilacao`) + fichas da KB.
2. **Respostas candidatas**: 30B, DeepSeek-R1 (com o raciocínio) e, depois do 1.º ciclo, o próprio Aurora Pro.
3. **Seleção**: um juiz compara as candidatas; números de fichas da KB são verificados por regra. Fica só a melhor, e só se a
   nota for ≥ 4/5. Por isso o aluno aprende com respostas **melhores do que as de cada professor sozinho**.
4. **Treino**: Pro = QLoRA 4-bit no Qwen3-32B (respostas + raciocínios do DeepSeek no modo `/think`);
   Flash = LoRA no Qwen3-4B com as respostas finais do Pro.

## Critérios para entrar em produção (nunca automático)
- Juiz (exemplos de teste nunca vistos): Pro ganha ou empata ≥ 55 % contra o 30B e contra o DeepSeek.
- Exame «factos nus»: Pro ≥ 30B; Flash ≥ aurora-4b atual.
- Exames de línguas e BTP sem regressão; zero respostas vazias.
- Velocidade: Flash ≥ 150 tok/s; Pro modo rápido ≥ 40 tok/s.

## Fases
| Fase | O quê | Duração GPU (estimativa) |
|---|---|---|
| 0 | Recolha de exemplos em produção (ligada a 9/12) | contínua |
| 1 | Ronda 3 factual + 1.º ciclo Flash (noite de 9→10/12) | ~4–5 h |
| 2 | Qwen3-32B como Pro v0 (sem treino) + exames comparativos | ~1 h |
| 3 | Ciclo Pro: «melhor de» + QLoRA 32B + exames | ~5–7 h por ciclo |
| 4 | Flash destilado do Pro | ~2–3 h por ciclo |
| 5 | Troca para Pro + Flash (só com os critérios cumpridos, decisão do utilizador) | — |

## Riscos
- Um aluno raramente ultrapassa o professor em conhecimento geral; o ganho vem da seleção «melhor de», da KB e dos motores.
- Respostas de produção podem conter dados de clientes: ficam só no servidor da Aurora e servem só para treino.
- Custo: H100 ≈ 2,73 €/h; um ciclo Pro ≈ 14–19 €.
