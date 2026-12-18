#!/bin/bash
# 1) chave do ConstruPilot: 10 → 60 pedidos/minuto (e 6 em simultâneo); 2) contexto do modelo rápido; 3) testes
U=/opt/aurora/core/aurora_unified; PY=/opt/aurora/venv/bin/python; T=$(date +%Y%m%d%H%M)
set -a; . /etc/aurora/aurora.env; set +a
cd $U && $PY - <<'PY'
import json, time, collections, glob, os, shutil, keystore, config
shutil.copy(config.DATA / "keys.json", str(config.DATA / "keys.json") + ".antes_60rpm_" + time.strftime("%Y%m%d%H%M"))
ks = keystore.list_keys()
alvo = [k for k in ks if "construpilot" in (str(k.get("label")) + str(k.get("client"))).lower() and k.get("status") == "active"]
for k in ks: print("chave", k["id"], k.get("label"), "| estado", k.get("status"), "| pedidos/min", k.get("rate_chat"), "| simultâneos", k.get("max_conc"), "| modelos", k.get("models") or "todos")
for k in alvo:
    keystore.update(k["id"], actor="claude", rate_chat=60, max_conc=6)
    n = keystore.get(k["id"]); print("ALTERADA", n["id"], n.get("label"), "→ pedidos/min", n.get("rate_chat"), "simultâneos", n.get("max_conc"))
if not alvo: print("NENHUMA chave ativa com o nome construpilot")
ids = {k["id"] for k in alvo}
c = collections.Counter(); m = collections.Counter(); maior = 0
for f in sorted(glob.glob(str(config.DATA / "usage" / "usage-*.jsonl")))[-2:]:
    for l in open(f):
        try: r = json.loads(l)
        except ValueError: continue
        if r.get("key_id") in ids or r.get("key") in ids:
            c[r.get("status")] += 1; m[r.get("model")] += 1; maior = max(maior, int(r.get("input_tokens") or r.get("prompt_tokens") or 0))
print("uso ConstruPilot (2 dias): estados", dict(c), "| modelos", dict(m), "| maior entrada (tokens)", maior)
PY
echo "== contexto do modelo rápido"
F=$(grep -oP '^CORE_FAST_MODEL=\K.*' /etc/aurora/aurora.env); echo "rápido: $F"; ollama show $F --modelfile 2>/dev/null | grep -i num_ctx
if ollama show $F --modelfile | grep -qiE "num_ctx +(4096|8192|16384)"; then
  ollama show $F --modelfile > /root/mf_rapido_$T
  sed -E 's/^(PARAMETER num_ctx).*/\1 32768/I' /root/mf_rapido_$T > /root/mf_rapido_32k && ollama create $F -f /root/mf_rapido_32k >/dev/null 2>&1 && echo "rápido: num_ctx 32768"
fi
systemctl restart aurora-gateway; sleep 6
echo "== teste: 60 000 caracteres pelos três modelos"
python3 - <<'PY'
import json, time, urllib.request
env = dict(l.strip().split("=", 1) for l in open("/etc/aurora/aurora.env") if "=" in l and not l.startswith("#"))
txt = "O código da obra é MIRANTE-2290. " + ("A cofragem da laje foi verificada e o betão chega às oito. " * 1000) + "\nQual é o código da obra? Responde só com o código."
for nome in ("CORE_FAST_MODEL", "CORE_PRO_MODEL"):
    mdl = env[nome]; t = time.time()
    b = json.dumps({"model": mdl, "messages": [{"role": "user", "content": txt}], "max_tokens": 600, "temperature": 0}).encode()
    r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/v1/chat/completions", b, {"Content-Type": "application/json"}), timeout=600))
    a = r["choices"][0]["message"]["content"]; u = r.get("usage", {})
    print("%-16s %-28s caracteres %d tokens %s %.1fs → %s" % (nome, mdl, len(txt), u.get("prompt_tokens"), time.time() - t, "PASSOU" if "2290" in a else "FALHOU"))
PY
ollama ps | head -6
echo "== regressão"; bash /root/reg_check4.sh 2>&1 | grep -E "RESULTADO|FALHA"
echo FIM_CP60
