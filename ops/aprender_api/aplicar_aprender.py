"""Liga aprender_api.guardar às rotas /v1/chat/completions e /v1/messages."""
import sys
p = "/opt/aurora/core/aurora_unified/app.py"; s = open(p).read()
if "aprender_api" in s: print("JA_APLICADO"); sys.exit(0)
def troca(a, b):
    global s
    assert s.count(a) == 1, "padrão não encontrado uma vez: " + a[:70]
    s = s.replace(a, b)
troca("orchestrator, worker_client, extras, visao_chat", "orchestrator, worker_client, extras, visao_chat, aprender_api")
troca('''        result = translate.chat_response(r.body, p["model"], c["rid"])
        headers = _headers(r, c["rid"])
''', '''        result = translate.chat_response(r.body, p["model"], c["rid"])
        headers = _headers(r, c["rid"])
        aprender_api.guardar(c, p, r.body)   # aprendizagem com pedidos reais (1/10 vai para o exame real)
''')
troca('''    p = translate.messages_request(b)
    r = await _core_chat(p, _principal(c))
''', '''    p = translate.messages_request(b)
    r = await _core_chat(p, _principal(c))
    aprender_api.guardar(c, p, r.body)   # aprendizagem com pedidos reais
''')
open(p, "w").write(s); print("APLICADO")
