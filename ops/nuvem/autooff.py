#!/usr/bin/env python3
"""Desliga esta máquina na Scaleway (poweroff: deixa de pagar a máquina) quando não há uso há 30 min.
Uso = pedidos à Aurora (DATA/usage) ou modelo carregado no Ollama (keep_alive 30 min, cobre também o túnel do PC).
A chave da API Scaleway está em /etc/aurora/scw.key (permissões 600); sem ela, não faz nada.
Um 'poweroff' dentro do Linux NÃO serve: a Scaleway continua a cobrar a máquina (modo standby)."""
import glob, json, os, time, urllib.request
IDLE = int(os.environ.get("AURORA_IDLE_MIN", "30")) * 60
LOG = "/var/log/aurora/autooff.log"
def log(m):
    with open(LOG, "a") as f: f.write(time.strftime("%Y-%m-%dT%H:%M:%S ") + m + "\n")
def main():
    try: key = open("/etc/aurora/scw.key").read().strip()
    except OSError: return
    if not key: return
    up = float(open("/proc/uptime").read().split()[0])
    if up < IDLE: return
    # pedidos à Aurora (DATA/usage) e à plataforma MyGaelon (o uvicorn escreve uma linha por pedido em mygaelon.out)
    last = max([os.path.getmtime(p) for p in glob.glob("/var/lib/aurora/data/usage/*.jsonl") + glob.glob("/var/log/aurora/mygaelon.out")] + [0])
    if time.time() - last < IDLE: return
    try:
        ps = json.load(urllib.request.urlopen("http://127.0.0.1:11434/api/ps", timeout=5)).get("models", [])
        if ps: return
    except Exception: pass
    conf = dict(l.split("=", 1) for l in urllib.request.urlopen("http://169.254.42.42/conf", timeout=5).read().decode().splitlines() if "=" in l)
    sid, zone = conf.get("ID"), conf.get("ZONE")
    req = urllib.request.Request("https://api.scaleway.com/instance/v1/zones/%s/servers/%s/action" % (zone, sid),
        data=json.dumps({"action": "poweroff"}).encode(), method="POST", headers={"X-Auth-Token": key, "Content-Type": "application/json"})
    try:
        urllib.request.urlopen(req, timeout=20); log("inativa ha %d min: poweroff pedido" % ((time.time() - last) // 60))
    except Exception as e: log("poweroff falhou: %s" % e)
main()
