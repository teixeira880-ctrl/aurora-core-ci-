# Leitor de plantas da Aurora (v1, em desenvolvimento)

O leitor usa três fontes, pela ordem em que confia nelas:
1. o texto exato da camada vetorial do PDF;
2. a visão do qwen4, que é o próprio cérebro da Aurora;
3. nunca um número que não esteja escrito.

A escala é a que está escrita na planta. Se não houver nenhuma, é deduzida das cotas: o comprimento da linha de cota no papel é comparado com o valor escrito, e o resultado é aproximado à escala normalizada mais próxima.
A saída é JSON validado contra o esquema. Se o modelo falhar, o leitor entrega só a parte determinística e nunca JSON inválido.

Resultados no Conflans (16/12/2026), em comparação com o dossier:
- p17, rés-do-chão: 5 de 5 divisões com as áreas exatas; escala 1:100 deduzida das cotas (16 de 19 concordam).
- p18, R+1: 16 de 16 divisões e 3 de 3 apartamentos. O texto «WC 1,22» vem desenhado duas vezes no PDF; o leitor ignora a repetição.
- p19, R+2: 16 de 16 divisões e 3 de 3 apartamentos; escala 1:100 (25 de 25 cotas concordam).
- p3: implantação 352,70 m² e área de pavimento 346,6 m²; escala 1:200.
