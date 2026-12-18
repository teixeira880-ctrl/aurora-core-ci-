from chaves import atualizar
def base(): return {"id": "abc", "rate_chat": 10, "max_conc": 2, "rate_steps": 120, "daily_requests": 0}
k = atualizar(base(), rate_chat=60, max_conc="6"); assert k["rate_chat"] == 60 and k["max_conc"] == 6
for mau in ({"rate_chat": 0}, {"max_conc": -1}, {"id": "x"}, {"rate_chat": "muito"}, {"cor": 1}, {"daily_requests": -5}, {"rate_chat": 5.5}):
    k = base()
    try:
        atualizar(k, **mau); raise SystemExit("devia falhar: %s" % mau)
    except ValueError:
        pass
    assert k == base(), (mau, k)
k = base()
try: atualizar(k, rate_chat=50, max_conc=0)
except ValueError: pass
assert k == base(), "não pode alterar parcialmente"
assert atualizar(base(), daily_requests=0)["daily_requests"] == 0
print("OK")
