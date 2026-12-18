"""Constrói o índice da base de legislação a partir de AURORA_KB_*.txt (texto consolidado do DRE).
Uso: python kb_build.py [pasta_raw] [index.json]   (por omissão: C:\\temp\\aurora-run\\data\\kb\\raw → ..\\index.json)"""
import sys
from pathlib import Path
for p in (Path(r"C:\temp\aurora-core\aurora_unified"), Path(__file__).resolve().parents[2] / "aurora_unified"):
    if (p / "kb.py").exists(): sys.path.insert(0, str(p)); break
import kb   # noqa: E402

raw = Path(sys.argv[1] if len(sys.argv) > 1 else r"C:\temp\aurora-run\data\kb\raw")
out = Path(sys.argv[2] if len(sys.argv) > 2 else raw.parent / "index.json")
fs = sorted(raw.glob("AURORA_KB_*.txt"))
if not fs:
    print("Nenhum ficheiro AURORA_KB_*.txt em %s. Mova-os para essa pasta e volte a correr." % raw); sys.exit(2)
for f in fs:
    print("%-34s %9d caracteres" % (f.name, len(f.read_text(encoding="utf-8", errors="replace"))))
cont = kb.build(raw, out)
print("\nArtigos/secções por diploma:", cont)
idx = kb.load(out)
for q in ("pé-direito mínimo habitação", "largura útil porta acessível", "isolamento sons aéreos entre fogos"):
    r = kb.search(idx, q, 1)
    print("teste <%s> -> %s" % (q, kb.citar(r[0]) if r else "nada"))
print("Índice:", out)
