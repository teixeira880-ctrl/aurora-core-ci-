"""Aurora local permanente para a app (Core + Gateway + worker) em 127.0.0.1:8790.
Usa o estado e a chave de teste de C:\\temp\\aurora-run (memória com as unidades validadas). Fechar a janela desliga tudo."""
import sys, time
from pathlib import Path
sys.path.insert(0, r"C:\temp\aurora-install")
import aurora_real_test as art

_ports = art.ports
art.ports = lambda: dict(_ports(), gateway=8790)   # porta fixa para a app
procs, c, base = art.start()
print("\nAurora ativa em", base, "\nEndereço para a app:  http://127.0.0.1:8790/v1")
print("Chave de teste local: C:\\temp\\aurora-run\\secrets\\chave_teste_local.txt\nNão feche esta janela enquanto usar a app.")
try:
    while all(p.poll() is None for p in procs.values()): time.sleep(2)
    print("Um serviço parou; ver C:\\temp\\aurora-run\\logs")
except KeyboardInterrupt:
    pass
finally:
    art.stop(procs)
