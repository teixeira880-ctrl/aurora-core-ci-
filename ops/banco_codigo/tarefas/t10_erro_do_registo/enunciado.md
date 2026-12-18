O treino rebentou com este erro:

```
Traceback (most recent call last):
  File "treinar.py", line 41, in passo
    ids = preparar(lote)["input_ids"]
  ...
RuntimeError: Number of dimensions of repeat dims can not be smaller than number of dimensions of tensor
```

Descobrimos que, quando o lote tem um só exemplo, `input_ids` chega como lista dentro de lista (`[[1, 2, 3]]`) e às vezes como `[[[1, 2, 3]]]`, em vez de `[1, 2, 3]`. Corrige `preparar` em `dados.py` para que `input_ids`, `attention_mask` e `labels` saiam sempre como lista simples de inteiros, seja qual for o aninhamento, sem mexer em lotes já corretos. Se `labels` não existir, cria-o igual a `input_ids`. Se `attention_mask` não existir, cria-o com uns.
