"""Gestão da GPU Scaleway a partir do porteiro, com a chave guardada em /etc/porteiro/config.json (nunca impressa).
Uso: python3 scw_gpu.py ver | parar | tipo H100-1-80G | ligar"""
import json, sys, time, urllib.request, urllib.error
c = json.load(open("/etc/porteiro/config.json")); Z = c.get("scw_zone", "fr-par-2"); S = c["scw_server"]
API = "https://api.scaleway.com/instance/v1/zones/%s" % Z
def pedir(m, url, corpo=None):
    r = urllib.request.Request(url, method=m, data=json.dumps(corpo).encode() if corpo is not None else None,
                               headers={"X-Auth-Token": c["scw_key"], "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=60) as f: return f.status, json.loads(f.read() or b"{}")
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b"{}")
def servidor(): return pedir("GET", API + "/servers/" + S)[1]["server"]
def ver():
    s = servidor()
    print("estado:", s["state"], "| tipo:", s["commercial_type"], "| host:", s.get("hostname"), "| ip:", (s.get("public_ip") or {}).get("address"))
    for k, v in (s.get("volumes") or {}).items(): print("  volume", k, v.get("volume_type"), round((v.get("size") or 0) / 1e9), "GB", v.get("name"))
    st, a = pedir("GET", API + "/products/servers/availability")
    for t in ("L40S-1-48G", "H100-1-80G", "L40S-2-48G", "H100-2-80G"): print("  disponibilidade", t, (a.get("servers") or {}).get(t, {}).get("availability"))
    st, p = pedir("GET", API + "/products/servers")
    for t in ("L40S-1-48G", "H100-1-80G"):
        x = (p.get("servers") or {}).get(t) or {}
        print("  produto", t, "| €/h", x.get("hourly_price"), "| volumes:", json.dumps(x.get("volumes_constraint")), "| scratch:", x.get("scratch_storage_max_size"), json.dumps(x.get("per_volume_constraint")))
def esperar(est, t=600):
    for _ in range(t // 10):
        s = servidor()["state"]
        if s == est: return True
        time.sleep(10)
    return False
a = sys.argv[1]
if a == "ver": ver()
elif a == "parar":
    print(pedir("POST", API + "/servers/%s/action" % S, {"action": "poweroff"})[0]); print("parada:", esperar("stopped", 900))
elif a == "tipo":
    st, r = pedir("PATCH", API + "/servers/" + S, {"commercial_type": sys.argv[2]}); print("PATCH", st, json.dumps(r)[:600])
elif a == "disco":   # aumenta o volume de arranque (Block Storage) para N GB; só aumenta, nunca reduz
    v = servidor()["volumes"]["0"]; vid = v["id"]
    st, b = pedir("GET", "https://api.scaleway.com/block/v1alpha1/zones/%s/volumes/%s" % (Z, vid)); atual = b.get("size", 0)
    novo = int(sys.argv[2]) * 10**9; print("volume", vid, "atual", round(atual / 1e9), "GB → pedido", sys.argv[2], "GB")
    if novo > atual:
        st, r = pedir("PATCH", "https://api.scaleway.com/block/v1alpha1/zones/%s/volumes/%s" % (Z, vid), {"size": novo}); print("PATCH", st, json.dumps(r)[:300])
        for _ in range(30):
            time.sleep(5); st, b = pedir("GET", "https://api.scaleway.com/block/v1alpha1/zones/%s/volumes/%s" % (Z, vid))
            if b.get("status") in ("in_use", "available") and b.get("size") == novo: break
        print("estado", b.get("status"), round(b.get("size", 0) / 1e9), "GB")
        if b.get("size") != novo: sys.exit(2)
elif a == "ligar":
    print(pedir("POST", API + "/servers/%s/action" % S, {"action": "poweron"})[0]); print("ligada:", esperar("running", 900))
ver() if a not in ("ver", "disco") else None
