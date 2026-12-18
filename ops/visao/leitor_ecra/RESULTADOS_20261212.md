# Leitor de ficheiros e de ecrã — teste 12/12/2026 (H100, isolado em /scratch)

PaddleOCR-VL-1.6 (Apache-2.0, 1,8 GB) — auto de medição digitalizado (página rodada 1,3°, ruído, desfoque):
- OCR: 100 % correcto (5 artigos, quantidades, preços, total 25 853,40 €, rodapé). 20,8 s/página.
- Tabela: estrutura correcta (6 colunas, 5 linhas + total). 20,0 s.

GUI-Owl-1.5-8B-Instruct (MIT, 17 GB) — capturas reais reduzidas (704x371 e 922x438). Coordenadas em escala 0-1000:
- Botão atualizar do Explorador: (150,108) — certo.
- Botão "Increase volume size" Scaleway: (460,750) — certo; leu tamanho 325 GB e custo €0,04225/h — certo.
- Ficheiro VIDEOV4.cmd: (219,561) — 2 linhas abaixo (erro). Imagens reduzidas a ~50 %; com resolução real deve melhorar.
- 1,2–4,4 s por resposta. Devolve JSON às vezes mal formado ("x": 219, 561) → precisa de leitor tolerante.

Correcção: resultado_vis.json falhou por encoding ascii (corrigido: encoding utf-8).

## Em produção (12/12/2026 11:20–11:30 UTC, regressão 24/24 em cada passo)
- Serviço aurora-visao (127.0.0.1:8796), modelos e venv em /opt/aurora-visao (disco principal), carga a pedido, liberta após 10 min.
- PDF digitalizado pelo gateway: PaddleOCR-VL leu a página inteira; com o contexto curto (≤ 6000 car.) a Aurora responde
  «total 25 853,40 €» e «3 820 kg a 1,35 €/kg» com citação [1] — antes respondia «as passagens não permitem responder».
- POST /v1/aurora/screen (scope vision): GUI-Owl devolve onde clicar (0-1000) em ~0,4–3,6 s.
