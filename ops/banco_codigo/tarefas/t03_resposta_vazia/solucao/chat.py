def responder(cliente, mensagens, max_tokens=400):
    r = cliente.completar(mensagens=mensagens, max_tokens=max_tokens, think=True)
    if not (r.get("content") or "").strip():
        r = cliente.completar(mensagens=mensagens, max_tokens=max_tokens, think=False)
    return r["content"]
