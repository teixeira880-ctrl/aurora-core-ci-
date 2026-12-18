from decimal import Decimal, ROUND_HALF_UP


def _c(x):
    return float(Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def preco_linha(qtd, preco_unit, iva_pct=0):
    base = Decimal(str(qtd)) * Decimal(str(preco_unit))
    return _c(base * (1 + Decimal(str(iva_pct)) / 100))
