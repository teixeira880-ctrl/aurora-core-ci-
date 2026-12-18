"""Liga visao_chat.py às rotas /v1/chat/completions e /v1/messages (substituições com verificação)."""
import sys
p = "/opt/aurora/core/aurora_unified/app.py"; s = open(p).read()
if "visao_chat" in s: print("JA_APLICADO"); sys.exit(0)
def troca(a, b):
    global s
    assert s.count(a) == 1, "padrão não encontrado uma vez: " + a[:60]
    s = s.replace(a, b)
troca("import config, keystore, core_client, lane, registry, tasks, translate, files as filestore, orchestrator, worker_client, extras",
      "import config, keystore, core_client, lane, registry, tasks, translate, files as filestore, orchestrator, worker_client, extras, visao_chat")
troca('''    p = translate.chat_request({**b, "stream": False})
    r = await _core_chat(p, _principal(c))
    result = translate.chat_response(r.body, p["model"], c["rid"])
    headers = _headers(r, c["rid"])
''', '''    if visao_chat.tem_media(b.get("messages")):   # imagens/ficheiros: modelo de visão local em vez de 400
        if "vision" not in c["key"]["scopes"]: raise ApiError(403, "permission_denied", "Key lacks permission for images")
        async with lane.heavy.slot():
            result = await visao_chat.openai(b, c["rid"])
        p = {"model": result["model"]}; headers = {"X-Aurora-Trace": c["rid"], "X-Aurora-Components": "gateway,vision"}
    else:
        p = translate.chat_request({**b, "stream": False})
        r = await _core_chat(p, _principal(c))
        result = translate.chat_response(r.body, p["model"], c["rid"])
        headers = _headers(r, c["rid"])
''')
troca('''    c = _ctx(request); p = translate.messages_request(await _json(request))
    r = await _core_chat(p, _principal(c))''', '''    c = _ctx(request); b = await _json(request)
    if visao_chat.tem_media(b.get("messages")):   # imagens/documentos: modelo de visão local em vez de 400
        if "vision" not in c["key"]["scopes"]: raise ApiError(403, "permission_denied", "Key lacks permission for images")
        async with lane.heavy.slot():
            return JSONResponse(await visao_chat.anthropic(b, c["rid"]), headers={"X-Aurora-Trace": c["rid"], "X-Aurora-Components": "gateway,vision"})
    p = translate.messages_request(b)
    r = await _core_chat(p, _principal(c))''')
open(p, "w").write(s); print("APLICADO")
