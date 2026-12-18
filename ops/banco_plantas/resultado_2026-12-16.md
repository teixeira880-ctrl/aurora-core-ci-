# Banco de plantas — 16/12/2026 (leitor v3 vs OpenAI gpt-5.5 em produção)

Método: valores em m² de cada página comparados com o texto vetorial do PDF (pymupdf/pdfplumber).
"Fora do texto" = valor que não está escrito na página (inventado ou calculado).
Referência humana confirmada só existe para Conflans.

| Processo | Certo | OpenAI gpt-5.5 | Aurora v3 | Diferença |
|---|---|---|---|---|
| Conflans (PDF) | RDC 5/5, R+1 19/19*, R+2 19/19, totais 352,7 / 346,6 | igual + somas calculadas | igual, escala 1:100 / 1:200 deduzida das cotas, ≤7,4 s/página | igual |
| Conflans R+1 só imagem | 19 valores | não testado | 18/19 (1,23 em vez de 1,22) | Aurora falha (1 valor errado) |
| Courneuve (9 p.) | áreas escritas no PDF | todas, 0 fora do texto (+1 soma marcada "hypothesis"), 227 s | todas (v2 perdia "20 m²" e "99 m²"), 0 fora do texto, 42 s, ≤7 s/página | igual |
| Ponta Delgada (19 p.) | áreas escritas no PDF | todas, 0 fora do texto, 390 s | todas (v2 perdia 896/319/277/0 m²), 0 fora do texto, 105 s; 6 divisões "(sem nome)" | igual em valores; nomes piores |
| ARQ08 (12 p.) | sem referência | não corrido | 4 páginas só imagem; valores mudam entre execuções (p3) | sem prova |
| Nexity, Warehouse, moradia DXF 12x9, prédio 6 ap. | sem referência | sem leitura | não testado (DXF não suportado) | sem prova |

JSON válido: 59/59 páginas (Aurora v3). Regressão do gateway 24/24.

\* O PDF tem "WC 1,22" desenhado duas vezes; visualmente são 16 divisões (soma 182,45). Falta confirmação do Martinho.

## Critério
Não passa: 6 processos sem prova, modo só-imagem com 1 valor errado e resultados não determinísticos, DXF por fazer.
A OpenAI continua ligada para a leitura de plantas.

## Leitor v4 (16/12, 10:00–10:20) — instalado na GPU, regressão 24/24
- Páginas sem texto: OCR (tesseract por/fra/eng) + visão; só se entrega o valor lido igual pelos dois. O resto vai para `ilegivel` ("a confirmar").
- Conflans só imagem (p17–19, 110 e 150 dpi, 2 execuções): 148 entregues, 148 certos, 0 errados, 24 a confirmar, 6/6 repetíveis.
- PDF com texto: valores iguais à v3 em Conflans, Courneuve, Ponta Delgada e ARQ08; Ponta Delgada sem divisões "(sem nome)" (I.S.).
- DXF pela rota: texto e cotas (fixtures planta_mm.dxf e plan_test.dxf).
- Tempo: máx. 55 s por página (ARQ08, imagem); JSON inválido 0.
