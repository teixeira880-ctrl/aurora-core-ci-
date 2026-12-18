# Formação de nível especialista — medição no conjunto de controlo AC-EXP-02 (2026-12-05)

**Desenho:** formação com AC-EXP-01 (13 perguntas de projeto corrigidas por Claude no papel de engenheiro/arquiteto) e medição com AC-EXP-02 (13 perguntas das mesmas especialidades, com dados e casos diferentes). O AC-EXP-02 foi escrito **antes** da formação e nunca serviu para criar conhecimento, motores ou regras de pré-seleção.
**Inferência real:** PC «cmrenov», `aurora-pro` (qwen3 4B), limite de 512 tokens por resposta.
**O que mudou entre as duas medições:**
- 10 motores determinísticos novos (`cp_engines/especialista.py`) com pré-seleção por regras;
- 11 unidades de conhecimento AC-KU-0038…0048 (KB v4, 46 notas na memória).

| AC-EXP-02 (controlo) | Antes (04:0x) | Depois (05:0x) |
|---|---|---|
| Nota automática, sem memória | 3,5/13 (27 %) | 9,5/13 (73 %) |
| Nota automática, com memória | 5,0/13 (38 %) | 10,0/13 (77 %) |
| **Nota manual (Claude), com memória** | **4,5/13 (35 %)** | **8,5/13 (65 %)** |

Revisão manual, depois da formação, com memória:

| Item | Resultado | Motivo |
|---|---|---|
| P02, P04, P05, P06, P08, P09, P10, P13 | OK | — |
| P01 | FALHOU | o motor recusou os parâmetros por o modelo lhes ter dado outros nomes; o modelo calculou k com d em metros |
| P03 | FALHOU | a mesma causa da P01 |
| P07 | FALHOU | o motor deu M_Rd = 3,336 kN·m certo, mas a "Resposta final" do modelo contradizia-o (0,00415 kN·m) |
| P11 | PARCIAL | o pé-direito estava certo; a área T3 do art. 67.º do RGEU não estava ensinada, e o modelo disse que "o RGEU não define" |
| P12 | FALHOU | rampa de 0,30 m: respondeu 6 %; o máximo admissível é 8 % |

**Leitura:**
- O ganho generaliza a dados novos sobretudo graças aos motores. Sem memória a nota passa de 27 % para 73 %, o que mostra que a maior parte vem dos motores e não da memória.
- A memória acrescenta pouco onde já existe motor. Ajuda na regulamentação: SCIE com motor e nota; RGEU só em parte.

**Correções feitas depois da medição** (não contam para a medição; confirmação em AC-DIAG-09, que não é inédito):
- sinónimos de nomes de parâmetros (P01, P03);
- guarda contra contradição entre o modelo e o motor, em que a resposta final do motor prevalece (P07);
- motor de rampa com interpolação (P12);
- **correção da minha própria referência de AC-EXP-01 P12:** o DL 163/2006 admite interpolação, por isso para 0,50 m o máximo é 7 % e não só 6 %.

**Limites desta avaliação:**
- as perguntas, as soluções e a correção são de Claude, não de engenheiros humanos;
- as unidades novas de método têm o estado "VALIDADO-CLAUDE" e requerem confirmação do Anexo Nacional por um engenheiro;
- 13 perguntas é pouco para conclusões estatísticas.

**Confirmação AC-DIAG-09** (não inédita; inferência real às 06:11):
- punçoamento (controlo P01), encurvadura lateral (controlo P03), madeira (controlo P07) e rampa (formação P12): 4/4 com e sem memória;
- na madeira com memória o modelo voltou a escrever uma resposta final errada; a guarda detetou-a e a versão seguinte retira essa linha, ficando só a do motor (teste E2E `test_contradicting_model_final_answer_is_removed`).
