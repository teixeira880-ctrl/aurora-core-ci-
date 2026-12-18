"""CLI: python keytool.py create|rotate|revoke|list  (run on the machine that hosts the gateway)."""
import argparse, sys
import keystore

p = argparse.ArgumentParser()
sub = p.add_subparsers(dest="cmd", required=True)
sub.add_parser("create")
r = sub.add_parser("rotate"); r.add_argument("--grace-minutes", type=int, default=0)
v = sub.add_parser("revoke"); v.add_argument("--id"); v.add_argument("--all", action="store_true")
sub.add_parser("list")
a = p.parse_args()

if a.cmd == "create":
    key, kid = keystore.create()
    print(f"KEY_ID={kid}\nAPI_KEY={key}\n(Shown only once. Only a hash is stored.)")
elif a.cmd == "rotate":
    key, kid = keystore.rotate(grace_seconds=max(0, a.grace_minutes) * 60)
    print(f"KEY_ID={kid}\nAPI_KEY={key}\n(Shown only once. Previous keys revoked or expiring.)")
elif a.cmd == "revoke":
    if not a.id and not a.all:
        sys.exit("use --id <id> or --all")
    print(f"revoked={keystore.revoke(a.id, a.all)}")
else:
    for e in keystore.list_keys():
        print(e)
