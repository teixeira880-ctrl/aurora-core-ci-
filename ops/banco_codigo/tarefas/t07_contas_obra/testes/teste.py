from contas import degraus, blocos_a_comprar
assert degraus(376, 17.5) == (22, 17.09), degraus(376, 17.5)
assert degraus(371, 19) == (20, 18.55)
assert degraus(350, 17.5) == (20, 17.5), degraus(350, 17.5)
assert degraus(300, 17.5)[0] == 18
assert blocos_a_comprar(80.90, 12.5, 3) == 1042, blocos_a_comprar(80.90, 12.5, 3)
assert blocos_a_comprar(80, 12.5, 0) == 1000
assert blocos_a_comprar(10, 10, 10) == 110, blocos_a_comprar(10, 10, 10)
print("OK")
