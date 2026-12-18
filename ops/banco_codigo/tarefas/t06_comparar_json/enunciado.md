`corrigir.py` compara a resposta JSON de um modelo com a resposta certa, campo a campo, com `campo_certo(esperado, obtido)`.
Números: tolerância relativa de 0,5 %. Texto: hoje compara à letra e falha quando o modelo muda espaços ou maiúsculas, ou quando devolve uma lista em vez de uma string separada por vírgulas.
Faz com que o texto compare sem diferenças de espaços e maiúsculas, e que uma lista valha o mesmo que os seus elementos separados por vírgula (em qualquer ordem). Os números continuam como estão; `True/False` comparam-se como booleanos (não como números).
