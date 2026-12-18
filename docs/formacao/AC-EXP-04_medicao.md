# Formação especialista, ciclo 2 — medição no conjunto de controlo AC-EXP-04 (2026-12-05)

**Desenho:** formação com AC-EXP-03 e medição com AC-EXP-04 (as mesmas 12 competências, com dados diferentes). O AC-EXP-04 foi escrito antes de qualquer formação e não serviu para criar motores, notas nem regras. **Inferência real** no PC «cmrenov», `aurora-pro` (qwen3 4B).
**Formação:** 10 motores novos (combinações EC0, esforço transverso/estribos, parafusos EC3-1-8, vento, lei da massa, escadas, laje numa direção, pilar curto, Rankine com sobrecarga, áreas RGEU) e 10 notas AC-KU-0049…0058 (KB v5, 56 notas).

| AC-EXP-04 (controlo) | Antes (13:5x–14:20) | Depois (14:31–14:55) |
|---|---|---|
| Nota automática, sem memória | 4,5/12 (38 %) | 11,0/12 (92 %) |
| Nota automática, com memória | 4,5/12 (38 %) | 11,5/12 (96 %) |
| **Nota manual (Claude), com memória** | **3,5/12 (29 %)** | **11,0/12 (92 %)** |

| AC-EXP-03 (formação) | Antes | Depois |
|---|---|---|
| Nota automática, com memória | 6,0/12 (50 %) | 11,0/12 (92 %) |

Revisão manual depois da formação, com memória:
- 10 OK.
- P02 PARCIAL: os valores do motor estão certos, mas o texto do modelo diz que "sem V_Ed não se pode calcular".
- P09 PARCIAL: o motor dá 3134 kN, mas o texto intermédio do modelo usa γc = 1,4 e chega a 111,5 kN antes da resposta final do motor.

**Falha de generalização encontrada no controlo e corrigida depois** (não conta para a medição):
- o sinal "−" tipográfico (cpi = −0,3) fazia recusar o parâmetro do motor do vento;
- a verificação de que o valor está no pedido passa a aceitar o valor absoluto.

**Correção feita durante o ciclo** (antes da medição):
- falso positivo da guarda contra contradições (AC-EXP-03 P09): passa a atuar só quando o motor foi pré-selecionado por regra.

**Leitura:**
- O ganho vem quase todo dos motores, como no ciclo 1: a nota sem memória (92 %) é praticamente igual à nota com memória.
- **Fraqueza que persiste:** o modelo de 4B continua a escrever texto que contradiz o motor (P02, P09). A resposta final do motor prevalece, mas o texto intermédio pode confundir quem lê.
- Próximo passo possível: quando há motor pré-selecionado, pedir ao modelo só a explicação qualitativa, sem refazer contas.

**Limites:**
- perguntas e correção de Claude, não de engenheiros humanos;
- notas novas em "VALIDADO-CLAUDE"; as áreas do RGEU vêm de fonte secundária ("VALIDADO-SECUNDARIO");
- 12 perguntas por conjunto.
