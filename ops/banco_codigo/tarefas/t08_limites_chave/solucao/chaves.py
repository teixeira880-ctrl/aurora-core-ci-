PERMITIDOS = {"rate_chat": 1, "max_conc": 1, "rate_steps": 1, "daily_requests": 0}


def atualizar(chave, **campos):
    novos = {}
    for k, v in campos.items():
        if k not in PERMITIDOS: raise ValueError(k)
        if isinstance(v, bool) or isinstance(v, float): raise ValueError(k)
        if isinstance(v, str):
            if not v.strip().isdigit(): raise ValueError(k)
            v = int(v)
        if not isinstance(v, int) or v < PERMITIDOS[k]: raise ValueError(k)
        novos[k] = v
    chave.update(novos)
    return chave
