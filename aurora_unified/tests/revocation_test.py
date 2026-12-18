"""Revoked keys stay revoked after keys.json is replaced by an older backup (rollback), and revoked keys never authenticate."""
import os, sys, shutil, json
D = "/tmp/ks_t"; shutil.rmtree(D, ignore_errors=True); os.makedirs(D); os.environ["AUA_DATA"] = D
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); import keystore as k
res = []
def t(n, ok): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n)
tok, kid = k.create(label="construpilot-old"); tok2, kid2 = k.create(label="outra"); pub = {"id": kid}
t("chave nova usa o prefixo chavedatuaaurora_", tok.startswith("chavedatuaaurora_") and len(tok) - len("chavedatuaaurora_") >= 43)
t("autentica antes de revogar", k.lookup(tok)[1] is None)
shutil.copy(D + "/keys.json", D + "/keys.backup.json")
t("revogar devolve 1", k.revoke(pub["id"]) == 1)
t("chave revogada deixa de autenticar", k.lookup(tok)[1] == "revoked")
t("outra chave intacta", k.lookup(tok2)[1] is None)
shutil.copy(D + "/keys.backup.json", D + "/keys.json")          # simulate a rollback/restore of an older keys.json
t("após restaurar keys.json antigo a chave continua REVOGADA", k.lookup(tok)[1] == "revoked")
t("outra chave continua ativa", k.lookup(tok2)[1] is None)
try: k.reactivate(pub["id"]); ok = k.lookup(tok)[1] == "revoked"
except Exception: ok = True
t("reativar/atualizar não ressuscita a chave", ok)
t("tombstone existe e não guarda a chave", os.path.exists(D + "/revoked.json") and tok not in open(D + "/revoked.json").read())
print("%d/%d" % (sum(res), len(res))); sys.exit(0 if all(res) else 1)
