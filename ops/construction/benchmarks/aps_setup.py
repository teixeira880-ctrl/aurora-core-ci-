"""Configura o Autodesk APS para a Aurora neste PC. As credenciais ficam só em C:\\temp\\aurora-run\\secrets\\aps.env.
Nada é mostrado no ecrã nem enviado a outro sítio além do pedido de token à Autodesk (1 pedido)."""
import asyncio, getpass, sys
sys.path.insert(0, r"C:\temp\aurora-core\aurora_unified")
import aps_md

TEMPLATE = aps_md.CRED_FILE.parent / "APS_PREENCHER.txt"

def from_template():
    """Valores colados no Bloc-notes: passam para aps.env e o ficheiro de texto é apagado. Nada é mostrado."""
    if not TEMPLATE.is_file(): return False
    vals = {}
    for line in TEMPLATE.read_text(encoding="utf-8-sig").splitlines():
        k, _, v = line.partition("=")
        if k.strip() in ("APS_CLIENT_ID", "APS_CLIENT_SECRET"): vals[k.strip()] = v.strip().strip('"')
    if not (vals.get("APS_CLIENT_ID") and vals.get("APS_CLIENT_SECRET")):
        print("O ficheiro APS_PREENCHER.txt ainda não tem os dois valores preenchidos."); return False
    aps_md.CRED_FILE.write_text("APS_CLIENT_ID=%s\nAPS_CLIENT_SECRET=%s\n" % (vals["APS_CLIENT_ID"], vals["APS_CLIENT_SECRET"]), encoding="utf-8")
    TEMPLATE.unlink(); print("Credenciais gravadas em", aps_md.CRED_FILE, "(o ficheiro de texto foi apagado)."); return True

print("Configuração Autodesk APS para a Aurora")
print("Use as credenciais da mesma aplicação APS da ConstruPilot (aps.autodesk.com > My Apps, ou APS_CLIENT_ID / APS_CLIENT_SECRET do servidor).")
if "--ficheiro" in sys.argv:
    if not from_template() and not aps_md.CRED_FILE.is_file(): sys.exit("Nada configurado.")
elif aps_md.CRED_FILE.is_file() and input("Já existe uma configuração. Substituir? (s/N): ").strip().lower() != "s":
    print("Mantida a configuração existente.")
else:
    cid = input("APS_CLIENT_ID: ").strip()
    sec = getpass.getpass("APS_CLIENT_SECRET (não aparece ao escrever): ").strip()
    if not cid or not sec: sys.exit("Nada gravado: faltam valores.")
    aps_md.CRED_FILE.parent.mkdir(parents=True, exist_ok=True)
    aps_md.CRED_FILE.write_text("APS_CLIENT_ID=%s\nAPS_CLIENT_SECRET=%s\n" % (cid, sec), encoding="utf-8")
    print("Gravado em", aps_md.CRED_FILE)
try:
    asyncio.run(aps_md.token())
    print("LIGACAO_AUTODESK=OK")
except aps_md.ApsError as e:
    print("LIGACAO_AUTODESK=FALHOU", e.code, str(e))
