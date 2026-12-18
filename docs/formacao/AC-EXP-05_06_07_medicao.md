# Ciclo 3 — internacional + modo de suposições: medição (2026-12-05)

Inferência real (Ollama local, aurora-pro, PC cmrenov), via `/v1/aurora/run`, memória isolada com a base indicada.
Correção automática (grade.py) e revisão manual por Claude. Não há revisão por engenheiro humano.

## O que foi feito

1. **Jurisdição** (`cp_engines/jurisdicao.py`): deteção do país no pedido (30 perfis: Europa, mundo árabe, África, Américas). Para cada país há um mapa de normas, e cada entrada tem um estado de verificação: oficial, secundária ou a confirmar. O prompt muda para o país detetado, e as normas desse país deixam de ser marcadas como "estrangeiras". Sem país indicado, aplica-se Portugal.
2. **Modo de suposições**: quando faltam dados, a Aurora assume valores típicos, lista-os em "Pressupostos (a confirmar)", calcula e pede confirmação. Os dados próprios do projeto, como a geometria e os ensaios, continuam a ser pedidos.
3. **Motores novos**:
   - `combinacoes_pais`: fatores verificados para PT/UE, Reino Unido, EUA, Arábia Saudita, Dubai, Egito, Colômbia, Canadá e África do Sul. México, Brasil, Peru e Itália são recusados, com indicação de "não verificado".
   - `conversao_unidades`: imperial ↔ SI com fatores exatos.
   - `viga_calculo`: momento e esforço transverso de cálculo com os fatores do país. Assume a sobrecarga típica (EN 1991-1-1 cat. A/B; IBC/ASCE 7: 40/50 psf) e o peso próprio da laje (25 kN/m³), sempre declarados.
4. **Base de conhecimento v6/v7**: 15 unidades novas (mapa de normas por país, conversões, sobrecargas típicas, método), com fontes.
5. **Correções genéricas**: sinónimos D/L; motor sem cargas ou sem valores recusado; aviso quando as cargas não estão majoradas; passo de cálculo planeado para combinações estrangeiras.

## Resultados (correção automática; com memória / sem memória)

| Exame | Papel | Antes | Depois v1 | Depois das correções |
|---|---|---|---|---|
| AC-EXP-05 | formação | 30 % / 40 % | 97 % / 83 % | 100 % / 93 % |
| AC-EXP-06 | held-out 1 (depois usado para corrigir P13/P14 e o planeamento) | 30 % / 27 % | 87 % / 57 % | 93 % / 70 % |
| AC-EXP-07 | held-out 2 (escrito antes de correr) | 58 % / 58 % (código v1) | — | 88 % / 88 % |

Revisão manual (com memória):
- AC-EXP-06 depois v1: ≈ 80 %.
- AC-EXP-07: ≈ 42 % → ≈ 71 %.
  - Falhas restantes: P06, onde "design bending moment" não foi reconhecido; P09, onde o modelo disse que a E.060 era portuguesa; P11, onde assumiu a geometria; P04, onde não detetou "house".
  - As falhas de P04, P06 e P09 foram corrigidas depois (84 testes). A verificação final em inferência real ficou instalada no PC, mas não foi executada: o PC estava a ser usado.

## Limites honestos

- O AC-EXP-06 deixou de ser held-out depois das correções; o AC-EXP-07 também ajudou a encontrar as 4 últimas correções.
- O mapa de normas cobre os países do held-out porque é um mapa geral.
- Fatores secundários (SBC, NSR-10, NBC, SANS, ECP, UK NA) foram lidos em fontes técnicas, não no texto oficial. Um engenheiro deve confirmá-los.
- O Anexo Nacional português da EN 1991-1-1 (q_k da categoria A = 2,0 e da categoria B = 3,0) não foi lido. Existe a NP EN 1991-1-1:2025.
- A Aurora continua cerca de 10× mais lenta do que os modelos comerciais (40 a 80 s por pedido) e às vezes trunca nas 512 palavras.
