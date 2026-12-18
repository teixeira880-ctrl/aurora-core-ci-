def campo_certo(esperado, obtido):
    if isinstance(esperado, (int, float)):
        try:
            return abs(float(obtido) - esperado) <= 0.005 * max(abs(esperado), 1e-9)
        except (TypeError, ValueError):
            return False
    return esperado == obtido
