"""Junta ao /var/lib/porteiro/keys.json (só hashes) as chaves de um keys.json e de ficheiros de texto com chaves.
Os ficheiros de texto são apagados no fim. Nunca imprime chaves."""
import hashlib, json, os, sys
DEST = "/var/lib/porteiro/keys.json"
PREF = ("chavedatuaaurora_", "cpk_")
d = json.load(open(DEST)) if os.path.exists(DEST) else {"keys": []}
tem = {e["hash"] for e in d["keys"]}
for f in sys.argv[1:]:
    if f.endswith(".json"):
        for e in json.load(open(f)).get("keys", []):
            if e.get("hash") and e["hash"] not in tem and e.get("status", "active") == "active":
                d["keys"].append({"hash": e["hash"], "label": e.get("label", "?"), "status": "active"}); tem.add(e["hash"])
    else:
        label = "telemovel"
        for l in open(f, encoding="utf-8", errors="replace"):
            l = l.strip()
            if l.startswith(PREF):
                h = hashlib.sha256(l.encode()).hexdigest()
                if h not in tem: d["keys"].append({"hash": h, "label": label, "status": "active"}); tem.add(h)
            elif l: label = l.split()[0][:60]
        os.remove(f)
os.umask(0o077); json.dump(d, open(DEST, "w"), indent=1)
print("chaves no porteiro: %d (%s)" % (len(d["keys"]), ", ".join(e["label"] for e in d["keys"])))
