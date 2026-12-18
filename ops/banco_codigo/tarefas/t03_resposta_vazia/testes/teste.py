from chat import responder
class C:
    def __init__(s, respostas): s.r = list(respostas); s.chamadas = []
    def completar(s, mensagens, max_tokens, think=True):
        s.chamadas.append(think); return s.r.pop(0)
c = C([{"content": "", "finish_reason": "length"}, {"content": "1 metro", "finish_reason": "stop"}])
assert responder(c, [{"role": "user", "content": "x"}]) == "1 metro" and c.chamadas == [True, False], c.chamadas
c = C([{"content": None, "finish_reason": "length"}, {"content": "ok", "finish_reason": "stop"}])
assert responder(c, []) == "ok"
c = C([{"content": "  \n", "finish_reason": "length"}, {"content": "ok2", "finish_reason": "stop"}])
assert responder(c, []) == "ok2"
c = C([{"content": "36,45 m²", "finish_reason": "stop"}])
assert responder(c, []) == "36,45 m²" and c.chamadas == [True]
c = C([{"content": "", "finish_reason": "length"}, {"content": "", "finish_reason": "length"}, {"content": "nunca", "finish_reason": "stop"}])
responder(c, []); assert len(c.chamadas) == 2, "só repete uma vez"
print("OK")
