O orçamento (`orcamento.py`) usa `precos.py`. Os preços saem sem IVA. Acrescenta IVA de forma configurável:
- `precos.preco_linha(qtd, preco_unit, iva_pct=0)` passa a devolver o total da linha com IVA, arredondado ao cêntimo (meio cêntimo arredonda para cima, ex.: 0,125 → 0,13).
- `orcamento.total(linhas, iva_pct=23)` passa o IVA a cada linha; `orcamento.resumo(linhas, iva_pct=23)` devolve um dicionário `{"sem_iva": ..., "iva": ..., "com_iva": ...}` coerente (`com_iva == sem_iva + iva` ao cêntimo).
O IVA por omissão do orçamento é 23 % (Portugal continental). Quem chama `preco_linha` sem IVA continua a obter o valor sem IVA.
