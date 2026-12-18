from precos import preco_linha
import orcamento
assert preco_linha(3, 10) == 30.0
assert preco_linha(1, 0.125) == 0.13, preco_linha(1, 0.125)
assert preco_linha(2, 10, 23) == 24.6
L = [(80.9, 12.5), (3, 7.333), (1, 0.005)]
r = orcamento.resumo(L)
assert r["sem_iva"] == round(orcamento.total(L, 0), 2), r
assert abs(r["com_iva"] - round(r["sem_iva"] + r["iva"], 2)) < 1e-9, r
assert abs(r["iva"] - r["sem_iva"] * 0.23) < 0.05, r
assert orcamento.total([(10, 10)]) == 123.0
assert orcamento.total([(10, 10)], iva_pct=6) == 106.0
print("OK")
