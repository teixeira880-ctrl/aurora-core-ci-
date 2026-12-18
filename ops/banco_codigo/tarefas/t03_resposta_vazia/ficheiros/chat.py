def responder(cliente, mensagens, max_tokens=400):
    r = cliente.completar(mensagens=mensagens, max_tokens=max_tokens, think=True)
    return r["content"]
