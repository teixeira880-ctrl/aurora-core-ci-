import time


def pedir(enviar, corpo, dormir=time.sleep):
    estado, cab, js = enviar(corpo)
    if estado != 200:
        raise RuntimeError("erro %s" % estado)
    return js
