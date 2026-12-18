"""Liga a Aurora ao espaço Tigris dela. As chaves ficam só em C:\\temp\\aurora-run\\secrets\\tigris.env; nada é mostrado no ecrã.
Depois de ligar: teste de escrita/leitura e cópia da base de legislação (kb\\raw e kb\\index.json) para o espaço."""
import sys
from pathlib import Path
sys.path.insert(0, r"C:\temp\aurora-core\aurora_unified")
import tigris_store as T

MODELO = T.CRED_FILE.parent / "TIGRIS_PREENCHER.txt"
CHAVES = ("TIGRIS_ACCESS_KEY_ID", "TIGRIS_SECRET_ACCESS_KEY", "TIGRIS_BUCKET")

if MODELO.is_file():
    vals = {}
    for line in MODELO.read_text(encoding="utf-8-sig").splitlines():
        k, _, v = line.partition("=")
        if k.strip() in CHAVES: vals[k.strip()] = v.strip().strip('"')
    if not all(vals.get(k) for k in CHAVES):
        sys.exit("O ficheiro TIGRIS_PREENCHER.txt ainda não tem os três valores preenchidos. Nada foi gravado.")
    T.CRED_FILE.write_text("".join("%s=%s\n" % (k, vals[k]) for k in CHAVES), encoding="utf-8")
    MODELO.unlink()
    print("Chaves gravadas em", T.CRED_FILE, "(o ficheiro de texto foi apagado).")
try:
    c = T.credenciais()
    T.put("aurora/ligacao.txt", "ligacao da Aurora")
    ok = T.get("aurora/ligacao.txt") == b"ligacao da Aurora"
    print("LIGACAO_TIGRIS=%s (espaço %s)" % ("OK" if ok else "FALHOU", c["TIGRIS_BUCKET"]))
    if not ok: sys.exit(1)
    kb = Path(r"C:\temp\aurora-run\data\kb")
    n = 0
    for f in sorted(list((kb / "raw").glob("AURORA_KB_*.txt")) + [kb / "index.json"]):
        if f.is_file():
            T.put("kb/" + (f.name if f.name == "index.json" else "raw/" + f.name), f.read_bytes()); n += 1
    print("Base de legislação copiada para o espaço: %d ficheiros" % n)
    print("No espaço:", len(T.listar("kb/")), "ficheiros em kb/")
except T.TigrisError as e:
    print("LIGACAO_TIGRIS=FALHOU", e)
