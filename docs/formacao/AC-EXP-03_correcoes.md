# AC-EXP-03 — Correção das respostas da Aurora (formação ciclo 2)

**Corretor:** Claude, no papel de engenheiro e arquiteto. **Não é** uma correção de engenheiro humano. **Respostas corrigidas:** linha de base de 2026-12-05 13:3x (memória ligada), em `docs/evidencias/especialista2_antes_results.json`.

| # | Tema | Erro da Aurora | Correção | Nota | Aprendizagem |
|---|---|---|---|---|---|
| P01 | Combinações EC0 | Característica = 9,75 (igual ao ELU); frequente com ψ0; quase-permanente com ψ1 | ELU 1,35·5+1,5·2 = 9,75; car. 5+2 = 7,0; freq. 5+0,5·2 = 6,0; q.perm. 5+0,3·2 = 5,6 kN/m² | PARCIAL | AC-KU-0049 + `combinacoes_ec0` |
| P02 | V_Rd,c | Disse que faltavam V_Ed, f_yk e M_Ed (não são precisos) | k = 1,632; ρl = 12,57/(30·50) = 0,00838; V_Rd,c = 81,0 kN; mínimo 54,8 kN | FALHOU | AC-KU-0050 + `esforco_transverso_ec2` |
| P03 | Estribos | Fórmulas de V_Rd,max inventadas (243 kN, "não verifica"); motor errado (materiais) | Asw/s = 300 000/(450·434,8·2,5) = 6,13 cm²/m; V_Rd,max = 0,30·0,45·0,54·16,67/(2,5+0,4) = 419 kN ≥ 300 → verifica | FALHOU | idem |
| P04 | Parafusos | Assumiu fub = 600 MPa para a classe 8.8 e disse faltar fub | 8.8 → fub = 800 MPa, αv = 0,6: F_v,Rd = 0,6·800·157/1,25 = 60,3 kN; ×4 = 241 kN | FALHOU | AC-KU-0051 + `ligacao_aparafusada_ec3` |
| P05 | Vento | — | qb = 456 Pa; we = −1,14; wi = +0,19; w = −1,33 kPa | OK | AC-KU-0052 + `pressao_vento` |
| P06 | Lei da massa | — | R = 56,5 dB; +6 dB | OK | AC-KU-0053 + `lei_da_massa` |
| P07 | Escadas | Projeção horizontal = 0,18 m (confundiu-a com o espelho) | 16 × 0,18; c = 0,28; 2e+c = 0,64; projeção 15 × 0,28 = 4,20 m | PARCIAL | AC-KU-0054 + `escada` |
| P08 | Laje numa direção | Disse que faltavam fck/fyk (C25/30 e A500 estavam no pedido); só o motor de vigas deu M | M = 12·4,5²/8 = 30,4 kN·m/m; As = 4,86 cm²/m | PARCIAL | AC-KU-0055 + `laje_uma_direcao` |
| P09 | Pilar curto | Calculou bem (2,15 MN), mas a guarda de contradição apagou a resposta certa porque o motor usado (materiais) não calculava N_Rd: **falso positivo da guarda** | N_Rd = 1800 + 349,6 = 2150 kN | OK (a guarda foi corrigida: só atua com motor pré-selecionado) | AC-KU-0056 + `pilar_curto_ec2` |
| P10 | Rankine com sobrecarga | Impulso da sobrecarga sem Ka (q·H = 40 kN/m) | Pq = Ka·q·H = 13,3; Pγ = 48,0; total 61,3 kN/m; M = 90,7 kN·m/m | PARCIAL | AC-KU-0057 + `impulso_rankine` |
| P11 | RGEU áreas | Interpretou "fogo" como **incêndio** e disse que o RGEU não define T2 | Fogo = habitação; T2 → 72 m² (art. 67.º) | FALHOU | AC-KU-0058 + `rgeu_area_bruta` |
| P12 | Dados insuficientes | Pediu os dados certos (usou "concreto") | — | OK | — |

**Nota manual (memória ligada, antes): 4 OK + 4 PARCIAL + 4 FALHOU = 6,0/12 (50 %).**

**Padrões novos do modelo de 4B:**
- Pede dados que não são precisos (P02, P08), o contrário de inventar, mas igualmente errado.
- Confunde o significado de termos portugueses ("fogo" = habitação, não incêndio).
- Esquece coeficientes intermédios (Ka na sobrecarga; ψ nas combinações).
- A guarda contra contradições introduzida no ciclo 1 tinha um falso positivo, corrigido.
