import importlib.util, json, sys, httpx, pymupdf
sp = importlib.util.spec_from_file_location("lp", "/opt/aurora-plantas/leitor.py"); L = importlib.util.module_from_spec(sp); sp.loader.exec_module(L)
L.OLLAMA_NATIVO = "http://127.0.0.1:11437/api/chat"
orig = httpx.post
def espiar(url, json=None, timeout=None, **k):
    r = orig(url, json=json, timeout=timeout, **k)
    print("PEDIDO fmt=%s think=%s imgs=%d" % (type(json.get("format")).__name__, json.get("think"), sum(len(m.get("images") or []) for m in json["messages"])))
    print("RESPOSTA", r.status_code, r.text[:700].replace("\n", " ")); return r
L.httpx.post = espiar
im = pymupdf.open("/scratch/banco_plantas/imagens/conflans_p18_150.png"); d = pymupdf.open("pdf", im.convert_to_pdf())
try: p = L.ler_pagina(d, 0); print("RESULTADO", json.dumps({k: p[k] for k in ("divisoes", "ilegivel")}, ensure_ascii=False)[:600])
except Exception as e: import traceback; traceback.print_exc()
