from cliente import pedir
def fila(*rs):
    rs = list(rs); n = []
    def enviar(c): n.append(1); return rs.pop(0)
    return enviar, n
esperas = []
e, n = fila((429, {"Retry-After": "3"}, None), (503, {}, None), (200, {}, {"ok": 1}))
assert pedir(e, {}, dormir=esperas.append) == {"ok": 1} and esperas == [3, 2] and len(n) == 3, esperas
esperas = []
e, n = fila((429, {}, None), (429, {}, None), (429, {}, None), (429, {}, None))
try: pedir(e, {}, dormir=esperas.append); raise SystemExit("devia falhar")
except RuntimeError as x: assert "429" in str(x)
assert esperas == [1, 2, 4] and len(n) == 4, (esperas, len(n))
esperas = []
e, n = fila((401, {}, None))
try: pedir(e, {}, dormir=esperas.append); raise SystemExit("devia falhar")
except RuntimeError as x: assert "401" in str(x)
assert esperas == [] and len(n) == 1
esperas = []
e, n = fila((429, {"Retry-After": "120"}, None), (200, {}, {"ok": 2}))
assert pedir(e, {}, dormir=esperas.append) == {"ok": 2} and esperas == [30]
print("OK")
