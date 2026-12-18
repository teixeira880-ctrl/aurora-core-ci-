import time


def pedir(enviar, corpo, dormir=time.sleep):
    estado = None
    for i in range(4):
        estado, cab, js = enviar(corpo)
        if estado == 200:
            return js
        if estado not in (429, 503) or i == 3:
            break
        ra = (cab or {}).get("Retry-After")
        try: espera = min(float(ra), 30) if ra is not None else 2 ** i
        except ValueError: espera = 2 ** i
        dormir(int(espera) if float(espera).is_integer() else espera)
    raise RuntimeError("erro %s" % estado)
