# Motores ConstruPilot — lote 2 (2026-12-05/06)

Origem: teixeira880-ctrl/construpilot.pt @ e33554d. Os cálculos foram copiados sem alterações; mudaram apenas os imports.
Os adaptadores estão em `aurora_unified/cp_engines/construpilot_lote2.py`, com parâmetros em português e sem preços.

## Motores novos na Aurora

| Motor | Módulo ConstruPilot | Validação |
|---|---|---|
| amarracao_ec2 | structuro_anchorage | teste do ConstruPilot (Ø16 C25: lb,rqd ≈ 647 mm) e cálculo à mão |
| laje_duas_direcoes | structuro_slab2way | notas de cálculo de um gabinete francês (laje D3: M = 36,1 kN·m/m, ST50) |
| viga_continua | structuro_continuous | casos clássicos (−wL²/8; −0,1wL²; vãos desiguais) |
| alvenaria | calculators.masonry + regras da Aurora (vãos, bloco, desperdício) | AC-DIAG-01 C03 (191 blocos) |
| ladrilho, pintura, betao_volume | calculators | cálculo à mão |
| cobertura_inclinada | roofing | A/cos(arctan i) |
| impermeabilizacao_terraco | waterproofing | (A + P·h)·1,10·1,05 |
| canalizacao_dtu | dtu_plomberie (França) | tabelas do DTU 60.11 do ConstruPilot |

Base de conhecimento v8: 8 notas novas (AC-KU-0074 a 0081). Explicam o que cada motor faz, as fórmulas e os limites.

## Correções feitas a partir da 1.ª medição (genéricas)

1. A linha final do motor ficava vazia nos motores de medições, que devolvem listas de resultados. Agora o resumo lê "designação = quantidade unidade (encomendar N)".
2. Os parâmetros categóricos passaram a ser fixados por regra a partir do texto, e não pelo modelo:
   - apoios da laje;
   - material do telhado;
   - aparelhos sanitários, com quantidades ("dois lavatórios");
   - aderência;
   - fck lido de "C25/30" (o modelo tinha lido 30).
3. Alvenaria: os vãos, a dimensão modular do bloco e "sem desperdício" são lidos por regra.

## Resultados (correção automática; com memória / sem memória)

| Exame | Papel | Antes (KB v7) | Depois v1 (KB v8) | Confirmação (após correções) |
|---|---|---|---|---|
| AC-EXP-08 | formação | 29 % / 38 % | 83 % / 62 % | não corrido (interrompido) |
| AC-EXP-09 | held-out na 1.ª medição (depois as correções vieram também das falhas dele) | 33 % / 50 % | 75 % / 58 % | 10/11 itens concluídos com memória (P12 interrompido) / 9/12 = 75 % sem memória |

A confirmação parou às 01:18 depois de timeouts sucessivos de inferência (504): o PC estava a bateria e a ser usado.
As 3 falhas que ela revelou (pintura "sem teto", pendente "2 %" do DTU, "membrana betuminosa" sem a palavra "impermeabilização")
foram corrigidas por regra (91 testes OK) e instaladas, mas ainda não medidas em inferência real.
O exame AC-EXP-08 + AC-EXP-09 fica pronto a correr com duplo clique em `DIAGNOSTICO_MOTORES.cmd` (cerca de 55 min, de preferência com o PC ligado à corrente).

Verificação final do ciclo 3 (AC-EXP-07, mesmo PC): 100 % / 100 %. As 4 correções vieram desse exame, por isso não conta como held-out.

## Limites

- Laje em duas direções: o método é o do ConstruPilot (Pigeaud/BAEL com EC2), com malhas do catálogo francês. Em Portugal usam-se também tabelas de Bares/Marcus, e os valores podem diferir. Para o uso português falta um engenheiro validar.
- Viga contínua: um só caso de carga, sem alternância de sobrecargas.
- Medições: os rácios de argamassa, cola, telhas, rolos e rendimento de tinta são indicativos e vêm do ConstruPilot. A Aurora diz que devem ser confirmados na ficha técnica.
- Canalização: só para França (DTU 60.11). Em Portugal aplica-se o DR 23/95.
- Ficam por integrar (próximo lote):
  - motores EC5 e EC7 do ConstruPilot (já copiados, ainda sem adaptador);
  - lintéis;
  - fendilhação e flecha (precisam do modelo estrutural);
  - escadas (stair_engine);
  - módulos de edifício completo (edificio_ba, bet_core).
