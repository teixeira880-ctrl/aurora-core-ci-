`contas.py` tem duas contas de obra com erros de arredondamento que dão material a menos:
- `degraus(altura_cm, espelho_max_cm)` devolve `(n, altura_de_cada)`: o número de espelhos tem de ser o mínimo que respeita a altura máxima (arredonda sempre para cima), e a altura de cada um com 2 casas.
- `blocos_a_comprar(area_m2, blocos_por_m2, perdas_pct)` devolve o número inteiro de blocos a comprar, com perdas, arredondado sempre para cima.
Cuidado com erros de vírgula flutuante (por exemplo 300/17,5 ou contas que dão exatamente um inteiro).
