import time
import leitor
pag = [(0.0, (i % 8000) * 0.001, 0.001, (i % 8000) * 0.001) for i in range(22000)] + [(0, 0, 10, 0), (10, 0, 10, 8), (10, 8, 0, 8), (0, 8, 0, 0)]
tr, cort = leitor.ler_tracos(pag)
assert len(tr) == len(pag) and cort is False, (len(tr), cort)
assert abs(leitor.area_retangulo(tr) - 80) < 1e-6
grande = [(0, 0, 1, 1)] * 250000
t = time.time(); tr, cort = leitor.ler_tracos(grande); dt = time.time() - t
assert cort is True and len(tr) == 200000, (len(tr), cort)
assert dt < 2, dt
tr, cort = leitor.ler_tracos([(0, 0, 1, 1)] * 200000)
assert cort is False and len(tr) == 200000
print("OK")
