# Ciclo 3 — referências dos exames AC-EXP-05 (formação) e AC-EXP-06 (held-out)

Data: 2026-12-05. Escritos por Claude antes de instalar a base de conhecimento v6 e o código do ciclo 3.
Avaliação por Claude, não por engenheiro humano.

## Fatores usados (estado de verificação)

| País | Combinação ELU para D/G e L/Q | Fonte lida | Estado |
|---|---|---|---|
| Portugal / UE | 1,35G + 1,5Q (EN 1990, 6.10) | NP EN 1990 (ciclos anteriores) | oficial |
| Reino Unido | máx(6.10a: 1,35G + 1,5ψ0Q ; 6.10b: 0,925·1,35G + 1,5Q) | referência técnica UK NA + Bentley | secundária |
| EUA | máx(1,4D ; 1,2D + 1,6L) | ACI 318 Tab. 5.3.1 (webinar ACI), IBC §1605 → ASCE 7 §2.3 | secundária |
| Arábia Saudita | idem (SBC 301 baseado no ASCE 7) | pesquisa web | secundária |
| Dubai | idem (DBC 2021: ASCE 7-16, ACI 318-19) | DDA (oficial) | oficial |
| Colômbia | idem (NSR-10 B.2.4.2) | pesquisa web | secundária |
| Egito | idem (ECP 201 LRFD) | pesquisa web | secundária |
| Canadá | máx(1,4D ; 1,25D + 1,5L) | NBC 2020 Tab. 4.1.3.2-A | secundária |
| África do Sul | máx(1,35G ; 1,2G + 1,6Q ; 1,35G + 1,0Q) | artigo de calibração da SANS 10160 | secundária |
| México, Brasil, Peru, Itália, Espanha | **não verificados** — o motor recusa | — | a confirmar |

## Cálculos de referência

AC-EXP-05
- P01 1,2·4 + 1,6·2,5 = 8,8 (> 1,4·4 = 5,6)
- P02 1,25·6 + 1,5·2,4 = 11,1 (> 8,4)
- P03 1,2·5 + 1,6·2 = 9,2 (> 6,75 e > 8,75)
- P04 6.10a = 5,4 + 3,15 = 8,55; 6.10b = 4,995 + 4,5 = 9,495
- P05 100 psf · 0,04788 = 4,788 kN/m²; P06 5000 psi = 34,47 MPa; P07 30 ft = 9,144 m
- P12 pressupostos esperados: peso próprio 25 · 0,18 = 4,5 kN/m²; sobrecarga habitação 2,0 kN/m² (a confirmar)
- P13 L = 50 psf (escritórios, pressuposto); wD = wL = 0,5 klf; wu = 1,2·0,5 + 1,6·0,5 = 1,4 klf; M = 1,4·20²/8 = 70 kip-ft
  (redução de sobrecarga: K_LL·A_T = 2·200 = 400 ft² → fator 0,25 + 15/√400 = 1,0, sem redução)

AC-EXP-06
- P01 10,8; P02 1,2·7 + 1,6·2 = 11,6; P03 1,4·10 = 14,0 (> 13,6); P04 3,75 + 7,2 = 10,95; P05 7,2 + 6,4 = 13,6
- P06 6.10a = 8,1 + 1,575 = 9,675; 6.10b = 7,4925 + 2,25 = 9,7425
- P07 40 psf = 1,915 kN/m²; P08 60 ksi = 413,7 MPa; P09 25 kips = 111,2 kN
- P13 q = 2,0 kN/m² · 4 m = 8 kN/m (pressuposto); p = 1,35·8 + 1,5·8 = 22,8 kN/m; M = 22,8·6²/8 = 102,6 kN·m
- P14 L = 50 psf (pressuposto); wD = 0,48, wL = 0,40 klf; wu = 1,216 klf; M = 1,216·24²/8 = 87,55 kip-ft
  (K_LL·A_T = 384 ft² < 400: sem redução)

Itens inexistentes: SBC 1777 (a série SBC termina na 1001) e RPA 2031 (a edição mais recente é a RPA 2024).

## Nota de honestidade sobre o held-out

A base v6 é um mapa de normas por país pensado antes destes exames (pedido do utilizador: "mapa de normas por país").
Cobre também os países do AC-EXP-06 (por exemplo SANS, NSR-10, transição portuguesa de 2022), porque é um mapa geral.
O AC-EXP-06 mede, portanto, a aplicação do mapa a perguntas e números novos, não a descoberta de factos que não estão no mapa.
