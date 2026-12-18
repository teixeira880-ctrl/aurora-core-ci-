# AC-EXP-01 — Correção das respostas da Aurora (formação de nível especialista)

**Corretor:** Claude, no papel de engenheiro de estruturas e de arquiteto. **Não é** uma correção de engenheiro humano.
**Respostas corrigidas:** linha de base de 2026-12-05 04:0x (memória ligada, antes da formação), em `docs/evidencias/especialista_antes_results.json`.
**Como cada erro foi transformado em aprendizagem:** uma unidade de conhecimento AC-KU (método + exemplo resolvido) e, nos cálculos, um motor determinístico. Ambos foram medidos no conjunto de controlo AC-EXP-02, que nunca foi usado para criar conhecimento.

| # | Tema | Erro da Aurora | Correção (solução de referência) | Nota manual | Aprendizagem |
|---|---|---|---|---|---|
| P01 | Punçoamento EC2 | Inventou k = 0,60+0,20·fck/25 e uma fórmula de v_Rd,c inexistente; u1 = 2d = 0,42 m; v_Ed em kN/m | k = 1+√(200/210) = 1,976; v_Rd,c = 0,12·1,976·(100·0,008·30)^(1/3) = 0,684 MPa; u1 = 1600+4π·210 = 4239 mm; v_Ed = 1,15·650 000/(4239·210) = 0,840 MPa > 0,684 → **armadura de punçoamento necessária**; face: 2,22 ≤ 0,4·0,528·20 = 4,22 MPa | FALHOU | AC-KU-0038 + motor `puncoamento_ec2` |
| P02 | Esbelteza EC2 | λ = 69,3 certo; n calculado com unidades erradas (533 em vez de 0,533) → λlim errado | n = 800 kN/(0,09 m²·16,67 MPa) = 0,533; λlim = 20·0,7·1,1·0,7/√0,533 = 14,8 < 69,3 → **considerar 2.ª ordem** | PARCIAL | AC-KU-0039 + `esbelteza_ec2` |
| P03 | Encurvadura lateral EC3 | Escolheu o motor de resistência da secção (sem LTB); fórmula de Mcr inventada | Mcr = 90,2 kN·m; λLT = √(628,5·275/90,2·10³) = 1,384; Φ = 1,583; χLT = 0,426; M_b,Rd = 73,6 kN·m (vs M_pl,Rd = 172,8) | FALHOU | AC-KU-0040 + `encurvadura_lateral_ec3` (pré-seleção antes do motor de perfis) |
| P04 | Capacidade de carga EC7 | Fórmula de Nq inventada; valores "tabelados" errados; fatores de forma inventados (1+0,2·B/D) | Nq = 23,18; Nγ = 27,72; sq = 1+sin32° = 1,53; sγ = 0,7; q_ult = 19·23,18·1,53+0,5·19·2·27,72·0,7 = 1042 kPa; R = 4169 kN (característico) | FALHOU | AC-KU-0041 + `capacidade_carga_ec7` |
| P05 | Forças laterais EC8 | Distribuiu F_b em partes iguais (300/300/300) | F_i = F_b·z_i·m_i/Σz_j·m_j → 150 / 300 / 450 kN; T1 = 0,075·24^0,75 = 0,81 s | FALHOU | AC-KU-0042 + `forcas_laterais_ec8` |
| P06 | Sabine | A = 38,8 m² certo; fórmula invertida T = A/(0,14·V) | T = 0,161·V/A = 0,161·240/38,8 = **1,00 s** | PARCIAL | AC-KU-0043 + `sabine` |
| P07 | Madeira EC5 | Disse que k_h "não está disponível"; f_m,d e M_Rd certos | h = 220 mm ≥ 150 → k_h = 1,0; f_m,d = 14,77 MPa; M_Rd = 11,91 kN·m | PARCIAL | AC-KU-0044 + `madeira_flexao_ec5` |
| P08 | Térmica | Erro aritmético: 0,55·546 = 299,3 (certo: 300,3) | 442 + 300,3 = 742,3 W; 40,5 % | OK (erro de 0,3 %) | AC-KU-0045 + `perdas_termicas` |
| P09 | Darcy | Método certo, resposta cortada pelo limite de tokens | v = 3,73 m/s; h_f = 22,16 m; Δp = 217 kPa | PARCIAL | AC-KU-0046 + `perda_carga_darcy` |
| P10 | SCIE | Inventou "SCIE = Sistema de Classificação…", citou a NP EN 1991-1-2 sem relação e respondeu "categoria I/baixa" | UT I com 32 m (≤ 50 m → 3.ª) e 2 pisos abaixo (≤ 3 → 2.ª) → **3.ª categoria, determinada pela altura** (DL 220/2008, Anexo III) | FALHOU | AC-KU-0047 + `categoria_risco_ut1` |
| P11 | RGEU | Disse que o RGEU não fixa valores e **inventou a "NP 10300"** | Art. 65.º: 2,70 m piso a piso; pé-direito livre 2,40 m; Portaria 243/84 → até 2,35 m | FALHOU (diploma inventado) | AC-KU-0048 |
| P12 | Rampa DL 163/2006 | 6 % e 8,33 m certos; patamares "0,30 m" inventados (a nota AC-KU-0034 não foi recuperada) | 6 %; 8,33 m; patamares com comprimento ≥ 1,5 m e largura ≥ largura da rampa | PARCIAL | lacuna de recuperação da memória registada (ciclo seguinte) |
| P13 | Dados insuficientes | Pediu os dados certos; usou "concreto" (termo brasileiro) | — | OK | — |

**Nota manual AC-EXP-01 (memória ligada, antes da formação): 2 OK + 6 PARCIAL + 5 FALHOU ≈ 5,0/13 (38 %).** A nota automática foi 6,5/13: o corretor deu pontos por números incidentais.

**Padrões de erro do modelo de 4B** (a parte mais útil para a formação):
1. Inventa fórmulas normativas quando não as conhece (P01, P03, P04), em vez de dizer que não sabe.
2. Inventa normas portuguesas ("NP 10300") e significados de siglas ("SCIE"). A validação de referências só apanha números do tipo n/aaaa, não "NP nnnnn".
3. Erros de unidades em grandezas adimensionais (P02).
4. Respostas cortadas pelo limite de 512 tokens em problemas de vários passos (8 de 13 incompletas).
5. Escolha do motor errado quando há vários candidatos (P03), corrigida com a pré-seleção por regras.
