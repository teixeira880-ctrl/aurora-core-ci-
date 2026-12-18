A função `numeros(txt)` em `leitura.py` extrai os números de uma resposta escrita por um modelo, para os comparar com o valor certo.
Falha em dois casos reais: o modelo escreve fórmulas em LaTeX como `1.011{,}25` ou `1\,449` (espaço fino), e escreve milhares com ponto à portuguesa (`1.042 blocos` quer dizer mil e quarenta e dois).
Corrige `numeros` para que esses casos devolvam os valores certos, sem estragar os casos que já funcionam (`36,45`, `2.5`, `1 042`, `12,15 m²`).
