"""Corre a comparação no PC: arranca a Aurora (mesma memória e chave de teste do diagnóstico), lê as chaves dos
modelos externos de C:\\temp\\aurora-run\\secrets\\chaves_comparacao.txt (linhas NOME=valor; nunca impressas) e
chama compare_models.py com os benchmarks dados (por omissão AC-DIAG-05 e AC-DIAG-04)."""
import os, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent)); sys.path.insert(0, str(HERE))
import aurora_real_test as art  # noqa: E402
import compare_models as cm     # noqa: E402

KEYS = Path(r"C:\temp\aurora-run\secrets\chaves_comparacao.txt")
ALLOWED = {"OPENAI_API_KEY", "OPENAI_MODEL", "GEMINI_API_KEY", "GEMINI_MODEL", "ANTHROPIC_API_KEY", "ANTHROPIC_MODEL"}


def main():
    if not KEYS.exists(): sys.exit("Falta o ficheiro %s" % KEYS)
    n = 0
    for line in KEYS.read_text(encoding="utf-8-sig").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = (x.strip() for x in line.split("=", 1))
            if k in ALLOWED and v: os.environ[k] = v; n += k.endswith("_API_KEY")
    print("chaves externas carregadas: %d" % n)
    if not n: sys.exit("Nenhuma chave preenchida em %s" % KEYS)
    procs, c, base = art.start()
    try:
        os.environ["AURORA_BASE"] = base
        os.environ["AURORA_KEY"] = c.headers["Authorization"].split(" ", 1)[1]
        sys.argv = [sys.argv[0]] + (sys.argv[1:] or ["AC-DIAG-05.json", "AC-DIAG-04.json"])
        cm.main()
    finally:
        art.stop(procs)


if __name__ == "__main__":
    main()
