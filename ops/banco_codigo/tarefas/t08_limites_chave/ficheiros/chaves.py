def atualizar(chave, **campos):
    for k, v in campos.items():
        chave[k] = v
    return chave
