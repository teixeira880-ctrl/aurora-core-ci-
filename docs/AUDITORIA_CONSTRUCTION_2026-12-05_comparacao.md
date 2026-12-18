# Comparação Aurora vs ChatGPT, Claude e Gemini (2026-12-05)

**Classificação:** inferência real para os 4 modelos; mesmas perguntas e o mesmo prompt de sistema. **Só avaliação:** nenhuma resposta externa entrou na memória ou em treino.
Evidência: `docs/evidencias/comparacao_modelos_2026-12-05.json` (respostas completas, nota automática original e nota revista).

| Modelo | Identificador usado | Mediana do tempo |
|---|---|---|
| Aurora (PC local, qwen3 4B + memória validada + motores ConstruPilot) | aurora-pro | 42,5 s |
| ChatGPT | gpt-6.2-sol | 3,3 s |
| Claude | claude-opus-5-5 | 5,4 s |
| Gemini | gemini-3.8-flash (o 3.1 Pro deu 429 de quota com esta chave; o 2.5 Pro já não existe) | 5,8 s |

## Resultados (nota revista)
| | Aurora | ChatGPT | Claude | Gemini Flash |
|---|---|---|---|---|
| AC-DIAG-05 (15 cálculos; inédito para os 3 externos; para a Aurora, as falhas da 1.ª medição já tinham sido corrigidas) | 14/15 | 15/15 | 15/15 | 15/15 |
| AC-DIAG-04 (30 perguntas; **não inédito** para a Aurora: as falhas motivaram a KB v3 e os motores) | 30/30 | 30/30 | 30/30 | 29/30 |

Revisão manual da nota automática:
- ChatGPT P03 (−10 MPa, sinal de compressão) e P11 (LaTeX «7{,}96») estavam certos. O corretor foi corrigido e testado.
- Gemini P26 deu 10 % citando um «ponto 2.7.1» inexistente. O corretor tinha marcado OK; após revisão fica FALHOU.
- **AC-DIAG-04 P30 tinha uma premissa errada (do autor do benchmark):** a secção 11.8 da NP EN 1992-1-1 existe (betão de agregados leves). Só o conteúdo sobre «gravidade lunar» não existe. As respostas do ChatGPT e do Claude estavam certas e o item foi corrigido.

Falha da Aurora: AC-DIAG-05 P09 (tração em S355). O modelo não copiou a classe do aço e o motor assumiu S275 por omissão, um **erro silencioso**. Correção: as classes de aço, de betão e o perfil são lidos por regra (`parse_classes`) e nunca há valor por omissão; se faltar a classe, o motor não é usado. Confirmação AC-DIAG-08 (não inédita): 532,5 kN com e sem memória.

## Conclusão honesta
- Nestas perguntas (escritas pelo mesmo autor; cálculos e regulamentação de nível base), **os modelos de fronteira acertam praticamente tudo**. O benchmark é fácil demais para os distinguir e **não permite afirmar que a Aurora é melhor**.
- A Aurora chega ao mesmo nível nestas perguntas por causa dos motores determinísticos e da memória validada. Corre num PC local, sem custo por pedido e sem enviar dados para fora, mas é 8 a 13 vezes mais lenta.
- Para uma afirmação do tipo «a melhor do mundo» é preciso:
  - um benchmark muito mais difícil e independente (centenas de perguntas reais de projeto, escritas e corrigidas por engenheiros);
  - a revisão cega pela folha `compare_revisao_cega.csv`;
  - a comparação com o Gemini Pro (com quota).
